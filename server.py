import websockets
import json
import time
import asyncio
from game import *
from base import BDmanager


class ServerTemplate:
    def __init__(self):
        self.dbo = BDmanager()
        self.players: dict[str, Player] = {}
        self.connected_clients: dict[str, websockets.WebSocketServerProtocol] = {}
        self.player_tasks: dict[str, dict] = {}
        self.update_interval = 0.033

        # Системы
        self.crafting_system = CraftingSystem()
        self.mutation_system = MutationSystem()
        self.map_generator = MapGenerator()
        self.world_generator = WorldGenerator()

        # self.game_objects: dict[str, dict] = {}
        # self.zones: dict[str, dict] = {}

        self._init_database()

    def _init_database(self):
        self.dbo.connect("playerdata.db")

    async def authenticate_player(self, websocket) -> str | None:
        """Процесс аутентификации игрока с возможностью повторных попыток"""
        await websocket.send(
            json.dumps({"type": "auth_request", "message": "Введите логин и пароль"})
        )

        max_attempts = 3
        attempts = 0

        try:
            async for message in websocket:
                if attempts >= max_attempts:
                    await websocket.send(
                        json.dumps(
                            {
                                "type": "auth_failed",
                                "message": "Превышено количество попыток",
                            }
                        )
                    )
                    return None

                data = json.loads(message)
                player_id = None

                if data["type"] == "login":
                    player_id = await self.handle_login(websocket, data)
                elif data["type"] == "register":
                    player_id = await self.handle_registration(websocket, data)
                else:
                    await websocket.send(
                        json.dumps(
                            {
                                "type": "auth_failed",
                                "message": "Неизвестный тип запроса",
                            }
                        )
                    )
                    attempts += 1
                    continue

                if player_id:
                    return player_id
                else:
                    attempts += 1

        except websockets.exceptions.ConnectionClosed:
            return None

        return None

    async def handle_login(self, websocket, data: dict):
        login = data.get("login")
        password_hash = data.get("password_hash")

        if not login or not password_hash:
            await websocket.send(
                json.dumps(
                    {"type": "auth_failed", "reason": "Логин и пароль обязательны"}
                )
            )
            return None

        success, player_id = self.dbo.authenticate_player(login, password_hash)
        if success:
            await websocket.send(
                json.dumps({"type": "auth_success", "message": "Успешный вход"})
            )
            return player_id
        else:
            await websocket.send(
                json.dumps(
                    {"type": "auth_failed", "message": "Неверный логин или пароль"}
                )
            )
            return None  # Явно возвращаем None

    async def handle_registration(self, websocket, data: dict) -> str | None:
        print(data)
        login = data.get("login")
        password_hash = data.get("password_hash")

        if len(login) == 0 or len(password_hash) == 0:
            await websocket.send(
                json.dumps(
                    {"type": "auth_failed", "reason": "Логин и пароль  обязательны"}
                )
            )
            return None

        if not self.dbo.check_login_availability(login):
            await websocket.send(
                json.dumps({"type": "auth_failed", "reason": "Данный логин уже занят"})
            )
            return None

        success, player_id = self.dbo.create_player_account(login, password_hash)

        if success:
            await websocket.send(
                json.dumps({"type": "auth_success", "message": "Успешная регистрация"})
            )
            return player_id
        else:
            await websocket.send(
                json.dumps(
                    {
                        "type": "auth_failed",
                        "message": f"Ошибка создания аккаунта: {player_id}",  # player_id содержит сообщение об ошибке
                    }
                )
            )
            return None

    async def handle_auth_data(self, websocket, data: dict):
        try:
            if data["type"] == "login":
                login, password_hash = data.get("login", "no-login"), data.get(
                    "password_hash", "000"
                )
                succes, player_id = self.dbo.authenticate_player(login, password_hash)
                if succes:
                    await websocket.send(
                        json.dumps(
                            {
                                "type": "player_id",
                                "player": self.dbo.load_player_data(player_id),
                            }
                        )
                    )
            elif data["type"] == "register":
                if self.dbo.check_login_availability(login):
                    succes, msg, player_data = self.dbo.create_player_account(
                        login, password_hash
                    )
                    if not succes:
                        await websocket.send(
                            json.dumps({"type": "register_failed", "reason": msg})
                        )
                    else:
                        await websocket.send(
                            json.dumps({"type": "player_data", "player": player_data})
                        )
        except Exception as e:
            print(
                f"Ошибка во время обработки auth данных от подключения {websocket}: {e}"
            )

    async def handle_connection(self, websocket, path: str = None) -> None:
        """
        Основной обработчик новых подключений.
        """

        try:
            player_id = await self.authenticate_player(websocket)
            if player_id is None:
                return

            # Инициализируем игрока
            player = await self.load_player_data(player_id)
            if player is None:
                await websocket.send(
                    json.dumps({"type": "error", "message": "Ошибка загрузки"})
                )
                return

            await self._init_authenticated_player(player_id, player, websocket)
            # Ждем завершения соединения
            await websocket.wait_closed()

        except Exception as e:
            print(f"Ошибка обработки подключения: {e}")
        finally:
            if player_id:
                await self.cleanup_player(player_id)

    async def _init_authenticated_player(self, player_id, player, websocket):
        """Инициализирует аутентифицированного игрока"""
        self.players[player_id] = player
        self.connected_clients[player_id] = websocket

        await websocket.send(
            json.dumps({"type": "player_id", "player": player.to_dict()})
        )
        await self._setup_player_listeners(player_id, websocket)
        print(f"Игрок {player_id} успешно аутентифицирован и подключен")

    async def _setup_player_listeners(self, player_id: str, websocket) -> None:
        """
        Настраивает все слушатели и задачи для игрока.
        """
        # Создаем задачи для параллельного выполнения
        message_task = asyncio.create_task(
            self.listen_player_messages(player_id, websocket)
        )
        update_task = asyncio.create_task(
            self.send_player_updates(player_id, websocket)
        )

        # Сохраняем задачи для управления
        self.player_tasks[player_id] = {
            "messages": message_task,
            "updates": update_task,
        }

        # Ждем завершения любой из задач (при ошибке или отключении)
        done, pending = await asyncio.wait(
            [message_task, update_task], return_when=asyncio.FIRST_COMPLETED
        )

        # Отменяем оставшиеся задачи
        for task in pending:
            task.cancel()

    async def listen_player_messages(self, player_id: str, websocket) -> None:
        """
        Основной цикл обработки входящих сообщений от конкретного игрока.
        """
        try:
            async for message in websocket:
                print(message)
                await self._process_player_message(player_id, message)
        except websockets.exceptions.ConnectionClosed:
            print(f"Соединение с игроком {player_id} закрыто")
        except Exception as e:
            print(f"Ошибка обработки сообщений игрока {player_id}: {e}")

    async def _process_player_message(self, player_id: str, message: str) -> None:
        """
        Обрабатывает одно сообщение от игрока.
        """
        try:
            data = json.loads(message)
            message_type = data.get("type")

            if not await self.validate_player_action(player_id, message_type, data):
                await self.connected_clients[player_id].send(
                    json.dumps({"type": "error", "message": "Действие не разрешено"})
                )
                return

            handlers = {
                "move": self.handle_player_move,
                "craft": self.handle_craft_request,
                "use_item": self.handle_item_use,
                "equip_item": self.handle_item_equip,
                "learn_mutation": self.handle_mutation_learn,
                "get_available_mutations": self.handle_mutation_request,
                "attack": self.handle_attack,
                "chat": self.handle_chat_message,
                "trade": self.handle_trade_request,
                "login": self.handle_auth_data,
                "register": self.handle_auth_data,
            }

            if message_type in handlers:
                await handlers[message_type](player_id, data)
            else:
                print(f"Неизвестный тип сообщения от {player_id}: {message_type}")

        except json.JSONDecodeError as e:
            print(f"Ошибка JSON от игрока {player_id}: {e}")
        except KeyError as e:
            print(f"Отсутствует ключ в данных от игрока {player_id}: {e}")

    async def send_player_updates(self, player_id: str, websocket) -> None:
        """
        Периодическая отправка обновлений состояния игры игроку.
        """
        while True:
            try:
                if player_id not in self.players:
                    break

                update_data = {
                    "type": "game_update",
                    # "timestamp": time.time(),
                    "nearby_players": [
                        # p.to_dict() for p in self.get_nearby_players(player_id)
                        {
                            "id": p.pid,
                            "health": p.health,
                            "max_health": p.max_health,
                            "position": p.position.to_dict(),
                            "size": p.size.to_dict(),
                        }
                        for p in self.get_nearby_players(player_id)
                    ],
                    "game_objects": self._get_nearby_objects(player_id),
                    "player_status": self.players[player_id].to_dict(),
                }

                await websocket.send(json.dumps(update_data))
                await asyncio.sleep(self.update_interval)

            except Exception as e:
                print(f"Ошибка отправки обновлений игроку {player_id}: {e}")
                break

    def _get_nearby_objects(self, player_id: str) -> list[dict]:
        """
        Возвращает объекты рядом с игроком (заглушка).
        """
        # TODO: Реализовать настоящую логику
        return []

    async def broadcast_to_nearby(
        self, player_id: str, data: dict, exclude_self: bool = True
    ) -> None:
        """
        Рассылает данные всем игрокам в радиусе видимости указанного игрока.
        """
        nearby_players = self.get_nearby_players(player_id)

        for player in nearby_players:
            if exclude_self and player.pid == player_id:
                continue

            if player.pid in self.connected_clients:
                try:
                    await self.connected_clients[player.pid].send(json.dumps(data))
                except Exception as e:
                    print(f"Ошибка рассылки игроку {player.pid}: {e}")

    async def broadcast_to_zone(
        self, zone_id: str, data: dict, exclude_players: list[str] = None
    ) -> None:
        """
        Рассылает данные всем игрокам в указанной зоне.
        """
        exclude_players = exclude_players or []

        for pid, player in self.players.items():
            if pid in exclude_players:
                continue

            # TODO: Реализовать проверку зоны игрока
            # current_zone = self.get_player_zone(pid)
            # if current_zone == zone_id:
            if pid in self.connected_clients:
                try:
                    await self.connected_clients[pid].send(json.dumps(data))
                except Exception as e:
                    print(f"Ошибка рассылки по зоне игроку {pid}: {e}")

    def get_nearby_players(
        self, player_id: str, view_distance: float = 300
    ) -> list[Player]:
        """
        Возвращает список игроков в радиусе видимости от указанного игрока.
        """
        current_player = self.players.get(player_id)
        if not current_player:
            return []

        nearby = []
        for player in self.players.values():
            if player.pid == player_id:
                continue

            distance = current_player.position.get_distance(player.position)
            if distance <= view_distance:
                nearby.append(player)

        return nearby

    def get_player_zone(self, player_id: str) -> str:
        """
        Определяет и возвращает ID зоны, в которой находится игрок.
        """
        # TODO: Реализовать настоящую логику определения зоны
        return "default_zone"

    async def handle_player_move(self, player_id: str, data: dict) -> None:
        """
        Обрабатывает движение игрока.
        """
        try:

            old_zone = self.get_player_zone(player_id)
            # Обновляем позицию
            self.players[player_id].position.x = data["x"]
            self.players[player_id].position.y = data["y"]

            new_zone = self.get_player_zone(player_id)

            if old_zone != new_zone:
                await self.handle_zone_change(player_id, old_zone, new_zone)

            # Уведомляем ближайших игроков
            await self.broadcast_to_nearby(
                player_id,
                {
                    "type": "player_update",
                    "player_id": player_id,
                    "x": data["x"],
                    "y": data["y"],
                },
            )

        except Exception as e:
            print(f"Ошибка обработки движения игрока {player_id}: {e}")

    async def handle_craft_request(self, player_id: str, data: dict) -> None:
        """
        Обрабатывает запрос на крафт.
        """
        try:
            recipe_id = data.get("recipe_id")
            player = self.players[player_id]

            if self.crafting_system.can_craft(recipe_id, player):
                self.crafting_system.craft(recipe_id, player)

                await self.connected_clients[player_id].send(
                    json.dumps(
                        {
                            "type": "craft_success",
                            "recipe_id": recipe_id,
                            "inventory": self.players[player_id].inventory.to_dict(),
                        }
                    )
                )
            else:
                await self.connected_clients[player_id].send(
                    json.dumps(
                        {
                            "type": "craft_failed",
                            "recipe_id": recipe_id,
                            "reason": "Недостаточно ресурсов или не выполнены требования",
                        }
                    )
                )

        except Exception as e:
            print(f"Ошибка крафта игрока {player_id}: {e}")
            await self.connected_clients[player_id].send(
                json.dumps({"type": "error", "message": f"Ошибка крафта: {str(e)}"})
            )

    async def handle_item_use(self, player_id: str, data: dict) -> None:
        """
        Обрабатывает использование предмета.
        """
        item_id = data.get("item_id")
        # TODO: Реализовать логику использования предмета
        print(f"Игрок {player_id} использует предмет {item_id}")

    async def handle_item_equip(self, player_id: str, data: dict) -> None:
        """
        Обрабатывает экипировку предмета.
        """
        item_id = data.get("item_id")
        slot = data.get("slot")
        # TODO: Реализовать логику экипировки
        print(f"Игрок {player_id} экипирует предмет {item_id} в слот {slot}")

    async def handle_mutation_learn(self, player_id: str, data: dict) -> None:
        """
        Обрабатывает изучение мутации.
        """
        try:
            mutation_id = data.get("mutation_id")
            player = self.players[player_id]

            if self.mutation_system.acquire_mutation(player, mutation_id):
                await self.connected_clients[player_id].send(
                    json.dumps({"type": "mutation_learned", "mutation_id": mutation_id})
                )
            else:
                await self.connected_clients[player_id].send(
                    json.dumps(
                        {
                            "type": "mutation_failed",
                            "mutation_id": mutation_id,
                            "reason": "Не выполнены требования",
                        }
                    )
                )

        except Exception as e:
            print(f"Ошибка изучения мутации игроком {player_id}: {e}")

    async def handle_mutation_request(self, player_id: str, data: dict) -> None:
        """
        Обрабатывает запрос информации о мутациях.
        """
        try:
            player = self.players[player_id]
            available_mutations = self.mutation_system.get_available_mutations(player)

            await self.connected_clients[player_id].send(
                json.dumps(
                    {"type": "available_mutations", "mutations": available_mutations}
                )
            )

        except Exception as e:
            print(f"Ошибка запроса мутаций игроком {player_id}: {e}")

    async def handle_attack(self, player_id: str, data: dict) -> None:
        """
        Обрабатывает атаку игрока.
        """
        target_id = data.get("target_id")
        attack_type = data.get("attack_type", "basic")

        # TODO: Реализовать логику боя
        print(f"Игрок {player_id} атакует {target_id} типом {attack_type}")

        # Уведомляем ближайших игроков
        await self.broadcast_to_nearby(
            player_id,
            {
                "type": "attack",
                "attacker_id": player_id,
                "target_id": target_id,
                "attack_type": attack_type,
            },
        )

    async def handle_chat_message(self, player_id: str, data: dict) -> None:
        """
        Обрабатывает чат-сообщение.
        """
        message = data.get("message", "").strip()
        channel = data.get("channel", "global")

        if not message:
            return

        # TODO: Добавить фильтрацию и модерацию

        # Рассылаем сообщение
        await self.broadcast_to_nearby(
            player_id,
            {
                "type": "chat_message",
                "player_id": player_id,
                "channel": channel,
                "message": message,
                # "timestamp": time.time(),
            },
            exclude_self=False,
        )

    async def handle_trade_request(self, player_id: str, data: dict) -> None:
        """
        Обрабатывает запрос на торговлю.
        """
        target_id = data.get("target_id")
        # TODO: Реализовать систему торговли
        print(f"Игрок {player_id} запрашивает торговлю с {target_id}")

    async def handle_zone_change(
        self, player_id: str, old_zone: str, new_zone: str
    ) -> None:
        """
        Обрабатывает смену зоны игроком.
        """
        print(f"Игрок {player_id} перешел из {old_zone} в {new_zone}")

        # Уведомляем игрока о смене зоны
        if player_id in self.connected_clients:
            await self.connected_clients[player_id].send(
                json.dumps(
                    {"type": "zone_changed", "old_zone": old_zone, "new_zone": new_zone}
                )
            )

    async def cleanup_player(self, player_id: str) -> None:
        """
        Полная очистка данных игрока при отключении.
        """
        try:
            # Отменяем все задачи игрока
            if player_id in self.player_tasks:
                for task_name, task in self.player_tasks[player_id].items():
                    if not task.done():
                        task.cancel()
                del self.player_tasks[player_id]

            # Сохраняем данные игрока
            await self.save_player_data(player_id)

            # Уведомляем других игроков
            await self.broadcast_to_nearby(
                player_id, {"type": "player_disconnected", "player_id": player_id}
            )

            # Удаляем из всех списков
            if player_id in self.players:
                del self.players[player_id]
            if player_id in self.connected_clients:
                del self.connected_clients[player_id]

            print(f"Игрок {player_id} отключен. Осталось игроков: {len(self.players)}")

        except Exception as e:
            print(f"Ошибка очистки игрока {player_id}: {e}")

    async def save_player_data(self, player_id: str) -> None:
        """
        Сохраняет данные игрока в постоянное хранилище.
        """
        if player_id in self.players:
            player_data = self.players[player_id].to_dict()
            self.dbo.save_player_data(player_id, player_data)
            print(f"Сохранены данные игрока {player_id}")

    async def load_player_data(self, player_id: str) -> Player | None:
        try:
            player_dict = self.dbo.load_player_data(player_id)
            if not player_dict:
                return None

            player = Player(
                pid=player_id,
                position=vector2(
                    player_dict.get("position", {}).get("x", 400),
                    player_dict.get("position", {}).get("y", 300),
                ),
                size=vector2(
                    player_dict.get("size", {}).get("x", 50),
                    player_dict.get("size", {}).get("y", 50),
                ),
                color=player_dict.get("color", "blue"),
                health=player_dict.get("health", 100),
                max_health=player_dict.get("max_health", 100),
                level=player_dict.get("level", 1),
                experience=player_dict.get("experience", 0),
            )

            # ЗАГРУЖАЕМ ИНВЕНТАРЬ ИЗ БД
            inventory_data = player_dict.get("inventory", {})
            if inventory_data:
                player.inventory.items = inventory_data.get("items", {})
                player.inventory.equipped = inventory_data.get("equipped", {})

            # ЗАГРУЖАЕМ МУТАЦИИ ИЗ БД
            mutations_data = player_dict.get("mutations", {})
            if mutations_data:
                player.mutations = mutations_data
            print(player.to_dict())
            return player

        except Exception as e:
            print(f"Ошибка загрузки данных игрока {player_id}: {e}")
            return None

    async def validate_player_action(
        self, player_id: str, action_type: str, data: dict
    ) -> bool:
        """
        Валидирует действие игрока.
        """
        # Базовые проверки
        if player_id not in self.players:
            return False

        # TODO: Добавить более сложную логику валидации
        # - Проверка cooldowns
        # - Проверка прав доступа
        # - Анти-чит проверки

        return True

    async def shutdown(self) -> None:
        """
        Корректное завершение работы сервера.
        """
        print("Завершение работы сервера...")

        # Сохраняем данные всех игроков
        for player_id in list(self.players.keys()):
            await self.save_player_data(player_id)

        # Отменяем все задачи
        for player_id, tasks in self.player_tasks.items():
            for task in tasks.values():
                if not task.done():
                    task.cancel()

        # Очищаем все списки
        self.players.clear()
        self.connected_clients.clear()
        self.player_tasks.clear()


async def main():
    server = ServerTemplate()

    # Запускаем сервер
    async with websockets.serve(server.handle_connection, "localhost", 8001):
        print("WebSocket сервер запущен на ws://localhost:8001")
        print("Используется ServerTemplate")

        try:
            await asyncio.Future()
        except KeyboardInterrupt:
            print("Получен сигнал завершения...")
        finally:
            await server.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
