import asyncio
import websockets
import json
import pygame
import math
import time
from dataclasses import dataclass
from game import Player, Inventory, CraftingSystem, MutationSystem
from helper import vector2, hash_password


@dataclass
class PlayerData:
    id: str
    x: float
    y: float
    color: str
    width: float
    height: float
    health: int
    max_health: int
    level: int


class GameClient:
    def __init__(self):
        # Инициализация Pygame
        pygame.init()
        self.screen_width = 800
        self.screen_height = 600
        self.screen = pygame.display.set_mode((self.screen_width, self.screen_height))
        pygame.display.set_caption("Многопользовательская игра")
        self.clock = pygame.time.Clock()

        # Состояние игры
        self.socket = None
        self.player_id = None
        self.player = Player(
            pid="unpidded",
            position=vector2(400, 300),
            size=vector2(50, 50),
            color="blue",
        )
        self.other_players: dict[str, PlayerData] = {}
        self.game_objects = []
        self.player_status = {}

        # Аутентификация
        self.auth_state = "not_authenticated"  # "not_authenticated", "authenticating", "authenticated", "failed"
        self.login_text = ""
        self.password_text = ""
        self.active_input = "login"  # "login" или "password"
        self.auth_message = ""

        # Игровые системы
        self.crafting_system = CraftingSystem()
        self.mutation_system = MutationSystem()

        # Тайминги
        self.last_update_time = 0
        self.update_rate = 33  # ~30 FPS
        self.last_ping_time = 0
        self.ping = 0

        # Управление
        self.is_mouse_down = False
        self.keys = {
            pygame.K_UP: False,
            pygame.K_DOWN: False,
            pygame.K_LEFT: False,
            pygame.K_RIGHT: False,
            pygame.K_w: False,
            pygame.K_s: False,
            pygame.K_a: False,
            pygame.K_d: False,
            pygame.K_e: False,  # Взаимодействие
            pygame.K_i: False,  # Инвентарь
            pygame.K_c: False,  # Крафт
            pygame.K_m: False,  # Мутации
        }

        # Интерфейс
        self.show_inventory = False
        self.show_crafting = False
        self.show_mutations = False
        self.chat_messages = []
        self.current_chat_message = ""

        # Цвета
        self.colors = {
            "background": (40, 44, 52),
            "my_player": (86, 156, 214),
            "other_player": (220, 163, 163),
            "text": (220, 220, 220),
            "ui_background": (30, 33, 40, 200),
            "health_bar": (198, 120, 121),
            "health_background": (60, 64, 72),
            "button": (78, 148, 206),
            "button_hover": (98, 168, 226),
        }

        # Шрифты
        self.font = pygame.font.Font(None, 24)
        self.small_font = pygame.font.Font(None, 16)
        self.title_font = pygame.font.Font(None, 32)

        self.running = True

    async def connect_websocket(self):
        """Подключение к WebSocket серверу"""
        try:
            self.socket = await websockets.connect("ws://localhost:8001")
            print("✅ Подключено к серверу")
            self.last_ping_time = time.time() * 1000

            # Запускаем задачу для прослушивания сообщений
            asyncio.create_task(self.listen_messages())

        except Exception as e:
            print(f"❌ Ошибка подключения: {e}")
            await asyncio.sleep(1)
            await self.connect_websocket()

    async def listen_messages(self):
        """Прослушивание сообщений от сервера"""
        try:
            async for message in self.socket:
                await self.handle_message(message)
        except websockets.exceptions.ConnectionClosed:
            print("🔌 Соединение закрыто, переподключение...")
            await asyncio.sleep(1)
            await self.connect_websocket()

    async def handle_message(self, message):
        """Обработка входящих сообщений"""
        try:
            data = json.loads(message)
            # print(f"📨 Получено сообщение: {data}")  # Debug

            if data["type"] == "auth_request":
                self.auth_state = "not_authenticated"
                self.auth_message = data.get("message", "Введите логин и пароль")

            elif data["type"] == "auth_success":
                self.auth_state = "authenticated"
                self.auth_message = data.get("message", "Успешная аутентификация")
                print("✅ Аутентификация успешна")

            elif data["type"] == "auth_error":
                self.auth_state = "failed"
                self.auth_message = data.get("message", "Ошибка аутентификации")
                print(f"❌ Ошибка аутентификации: {self.auth_message}")

            elif data["type"] == "player_data" or data["type"] == "player_id":
                # Загружаем данные игрока после успешной аутентификации
                player_data = data["player"]
                self.player_id = player_data["id"]
                self.player.position.x = player_data.get("x", 400)
                self.player.position.y = player_data.get("y", 300)
                self.player.health = player_data.get("health", 100)
                self.player.max_health = player_data.get("max_health", 100)
                self.player.level = player_data.get("level", 1)
                self.player.inventory.items = player_data.get("inventory").get("items")
                self.player.inventory.equipped = player_data.get("inventory").get("equippend")
                
                print(f"🎮 Загружены данные игрока: {self.player_id}")

            elif data["type"] == "game_update":
                current_time = time.time() * 1000
                self.ping = current_time - self.last_ping_time
                self.last_ping_time = current_time

                # Обновляем nearby игроков
                self.update_players(data.get("nearby_players", []))

                # Обновляем игровые объекты
                self.game_objects = data.get("game_objects", [])

                # Обновляем статус игрока
                self.player_status = data.get("player_status", {})

                # Обновляем данные игрока из статуса
                if "health" in self.player_status:
                    self.player.health = self.player_status["health"]
                if "max_health" in self.player_status:
                    self.player.max_health = self.player_status["max_health"]
                if "level" in self.player_status:
                    self.player.level = self.player_status["level"]

            elif data["type"] == "craft_success":
                self.add_chat_message(
                    f"Успешно скрафтен предмет: {data.get('recipe_id', 'Unknown')}"
                )
                self.player.inventory.items = data.get('inventory').get('items')
                self.player.inventory.equipped = data.get('inventory').get('equipped')

            elif data["type"] == "craft_failed":
                self.add_chat_message(
                    f"Крафт не удался: {data.get('reason', 'Unknown error')}"
                )

            elif data["type"] == "mutation_learned":
                self.add_chat_message(
                    f"Изучена мутация: {data.get('mutation_id', 'Unknown')}"
                )

            elif data["type"] == "mutation_failed":
                self.add_chat_message(
                    f"Не удалось изучить мутацию: {data.get('reason', 'Unknown error')}"
                )

            elif data["type"] == "available_mutations":
                self.available_mutations = data.get("mutations", [])

            elif data["type"] == "chat_message":
                player_id = data.get("player_id", "Unknown")
                message = data.get("message", "")
                self.add_chat_message(f"{player_id}: {message}")

            elif data["type"] == "player_moved":
                # Обновляем позицию игрока, если он в зоне видимости
                player_id = data.get("player_id")
                if player_id in self.other_players:
                    self.other_players[player_id].x = data.get(
                        "x", self.other_players[player_id].x
                    )
                    self.other_players[player_id].y = data.get(
                        "y", self.other_players[player_id].y
                    )

            elif data["type"] == "player_disconnected":
                player_id = data.get("player_id")
                if player_id in self.other_players:
                    del self.other_players[player_id]
                    self.add_chat_message(f"Игрок {player_id} покинул игру")

            elif data["type"] == "zone_changed":
                self.add_chat_message(
                    f"Вы перешли в зону: {data.get('new_zone', 'Unknown')}"
                )

        except json.JSONDecodeError as e:
            print(f"❌ Ошибка парсинга JSON: {e}")

    def hash_password(self, password: str) -> str:
        """Хэширует пароль для отправки на сервер"""
        return hash_password(password)

    async def send_auth_data(self, auth_type: str):
        """Отправка данных аутентификации на сервер"""
        if not self.login_text.strip() or not self.password_text.strip():
            self.auth_state = "failed"
            self.auth_message = "Логин и пароль не могут быть пустыми"
            return

        self.auth_state = "authenticating"
        self.auth_message = "Проверка данных..."

        try:
            auth_data = {
                "type": auth_type,
                "login": self.login_text.strip(),
                "password_hash": self.hash_password(self.password_text),
            }
            
            if self.socket:
                await self.socket.send(json.dumps(auth_data))
            else:
                self.auth_state = "failed"
                self.auth_message = "Соединение с сервером потеряно"
                
        except Exception as e:
            print(f"Ошибка отправки данных аутентификации: {e}")
            self.auth_state = "failed"
            self.auth_message = "Ошибка соединения"

    def add_chat_message(self, message):
        """Добавляет сообщение в чат"""
        self.chat_messages.append(message)
        if len(self.chat_messages) > 10:  # Ограничиваем историю чата
            self.chat_messages.pop(0)

    def update_players(self, players_data):
        """Обновление данных других игроков"""
        new_players = {}
        # print(players_data)
        for player in players_data:
            x = float(player.get("position", {}).get("x", 0))
            y = float(player.get("position", {}).get("y", 0))

            if not (math.isnan(x) or math.isnan(y)):
                player_id = player["id"]
                new_players[player_id] = PlayerData(
                    id=player_id,
                    x=x,
                    y=y,
                    color=player.get("color", "red"),
                    width=player.get("width", 40),
                    height=player.get("height", 40),
                    health=player.get("health", 100),
                    max_health=player.get("max_health", 100),
                    level=player.get("level", 1),
                )

        self.other_players = new_players

    async def send_movement(self, x, y):
        """Отправка движения на сервер"""
        if self.auth_state != "authenticated":
            return

        current_time = time.time() * 1000
        if current_time - self.last_update_time >= self.update_rate:
            self.player.position.x = x
            self.player.position.y = y

            await self.socket.send(json.dumps({"type": "move", "x": x, "y": y}))

            self.last_update_time = current_time

    async def send_chat_message(self, message):
        """Отправка сообщения в чат"""
        if message.strip() and self.auth_state == "authenticated":
            await self.socket.send(
                json.dumps({"type": "chat", "message": message.strip()})
            )

    async def send_craft_request(self, recipe_id):
        """Отправка запроса на крафт"""
        if self.auth_state == "authenticated":
            await self.socket.send(
                json.dumps({"type": "craft", "recipe_id": recipe_id})
            )

    async def send_mutation_request(self, mutation_id):
        """Отправка запроса на изучение мутации"""
        if self.auth_state == "authenticated":
            await self.socket.send(
                json.dumps({"type": "learn_mutation", "mutation_id": mutation_id})
            )

    async def request_available_mutations(self):
        """Запрос доступных мутаций"""
        if self.auth_state == "authenticated":
            await self.socket.send(json.dumps({"type": "get_available_mutations"}))

    def handle_pygame_events(self):
        """Обработка событий Pygame"""
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
                break

            # Обработка событий на экране аутентификации
            if self.auth_state != "authenticated":
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_RETURN:
                        # print("ENTER")
                        # Отправка данных аутентификации
                        if (
                            True
                        ):
                            asyncio.create_task(self.send_auth_data("login"))

                    elif event.key == pygame.K_TAB:
                        # Переключение между полями ввода
                        self.active_input = (
                            "password" if self.active_input == "login" else "login"
                        )

                    elif event.key == pygame.K_r and (
                        pygame.key.get_mods() & pygame.KMOD_CTRL
                    ):
                        # Ctrl+R для регистрации
                        asyncio.create_task(self.send_auth_data("register"))

                    elif event.key == pygame.K_BACKSPACE:
                        # Удаление символов
                        if self.active_input == "login":
                            self.login_text = self.login_text[:-1]
                        else:
                            self.password_text = self.password_text[:-1]
                    else:
                        # Ввод текста
                        if event.unicode.isprintable():
                            if self.active_input == "login":
                                if len(self.login_text) < 20:
                                    self.login_text += event.unicode
                            else:
                                if len(self.password_text) < 20:
                                    self.password_text += event.unicode
            else:
                # Обработка игровых событий
                if event.type == pygame.MOUSEBUTTONDOWN:
                    if event.button == 1:
                        self.is_mouse_down = True
                        x, y = event.pos
                        asyncio.create_task(self.send_movement(x, y))

                    self.handle_ui_click(event.pos)

                elif event.type == pygame.MOUSEBUTTONUP:
                    if event.button == 1:
                        self.is_mouse_down = False

                elif event.type == pygame.MOUSEMOTION:
                    if self.is_mouse_down:
                        x, y = event.pos
                        asyncio.create_task(self.send_movement(x, y))

                elif event.type == pygame.KEYDOWN:
                    if event.key in self.keys:
                        self.keys[event.key] = True

                    # Переключение интерфейсов
                    if event.key == pygame.K_i:
                        # print("TOGGLE INVENTORY")
                        self.show_inventory = not self.show_inventory
                        self.show_crafting = False
                        self.show_mutations = False
                    elif event.key == pygame.K_c:
                        self.show_crafting = not self.show_crafting
                        self.show_inventory = False
                        self.show_mutations = False
                    elif event.key == pygame.K_m:
                        self.show_mutations = not self.show_mutations
                        self.show_inventory = False
                        self.show_crafting = False
                        if self.show_mutations:
                            asyncio.create_task(self.request_available_mutations())
                    elif event.key == pygame.K_ESCAPE:
                        self.show_inventory = False
                        self.show_crafting = False
                        self.show_mutations = False

                    # Ввод чата
                    if event.key == pygame.K_RETURN:
                        if self.current_chat_message.strip():
                            asyncio.create_task(
                                self.send_chat_message(self.current_chat_message)
                            )
                            self.current_chat_message = ""
                    elif event.key == pygame.K_BACKSPACE:
                        self.current_chat_message = self.current_chat_message[:-1]
                    else:
                        # Добавляем символ к сообщению чата (только ASCII для простоты)
                        if (
                            len(self.current_chat_message) < 50
                            and event.unicode.isprintable()
                        ):
                            self.current_chat_message += event.unicode

                elif event.type == pygame.KEYUP:
                    if event.key in self.keys:
                        self.keys[event.key] = False

    def handle_ui_click(self, pos):
        """Обработка кликов по UI элементам"""
        if self.auth_state != "authenticated":
            return

        x, y = pos

        # Обработка кликов в интерфейсе крафта
        if self.show_crafting:
            recipe_buttons = self.get_crafting_recipe_buttons()
            for i, (rect, recipe_id) in enumerate(recipe_buttons):
                if rect.collidepoint(x, y):
                    asyncio.create_task(self.send_craft_request(recipe_id))

        # Обработка кликов в интерфейсе мутаций
        if self.show_mutations:
            mutation_buttons = self.get_mutation_buttons()
            for i, (rect, mutation_id) in enumerate(mutation_buttons):
                if rect.collidepoint(x, y):
                    asyncio.create_task(self.send_mutation_request(mutation_id))

    def handle_keyboard_movement(self):
        """Обработка движения с клавиатуры"""
        if self.auth_state != "authenticated":
            return

        speed = 5
        moved = False
        new_x = self.player.position.x
        new_y = self.player.position.y

        # Вверх
        if self.keys[pygame.K_UP] or self.keys[pygame.K_w]:
            new_y -= speed
            moved = True

        # Вниз
        if self.keys[pygame.K_DOWN] or self.keys[pygame.K_s]:
            new_y += speed
            moved = True

        # Влево
        if self.keys[pygame.K_LEFT] or self.keys[pygame.K_a]:
            new_x -= speed
            moved = True

        # Вправо
        if self.keys[pygame.K_RIGHT] or self.keys[pygame.K_d]:
            new_x += speed
            moved = True

        if moved:
            # Проверка границ
            new_x = max(20, min(self.screen_width - 20, new_x))
            new_y = max(20, min(self.screen_height - 20, new_y))
            asyncio.create_task(self.send_movement(new_x, new_y))

    def parse_color(self, color_str):
        """Парсинг цвета из строки в tuple RGB"""
        if color_str.startswith("rgb("):
            try:
                # Извлекаем числа из "rgb(255,0,0)"
                parts = color_str[4:-1].split(",")
                r = int(parts[0].strip())
                g = int(parts[1].strip())
                b = int(parts[2].strip())
                return (r, g, b)
            except:
                return (255, 0, 0)  # Красный по умолчанию
        elif color_str == "red":
            return (255, 0, 0)
        elif color_str == "blue":
            return (0, 0, 255)
        else:
            return (255, 0, 0)  # Красный по умолчанию

    def draw_auth_screen(self):
        """Отрисовка экрана аутентификации"""
        self.screen.fill((40, 44, 52))

        # Заголовок
        title_font = pygame.font.Font(None, 48)
        title = title_font.render("Аутентификация", True, (220, 220, 220))
        self.screen.blit(title, (self.screen_width // 2 - title.get_width() // 2, 100))

        # Поле логина
        login_label = self.font.render("Логин:", True, (220, 220, 220))
        self.screen.blit(login_label, (200, 200))

        login_bg_color = (
            (60, 64, 72) if self.active_input != "login" else (78, 148, 206)
        )
        pygame.draw.rect(
            self.screen, login_bg_color, (300, 195, 300, 40), border_radius=5
        )

        login_text = self.font.render(self.login_text, True, (220, 220, 220))
        self.screen.blit(login_text, (310, 200))

        # Поле пароля
        password_label = self.font.render("Пароль:", True, (220, 220, 220))
        self.screen.blit(password_label, (200, 260))

        password_bg_color = (
            (60, 64, 72) if self.active_input != "password" else (78, 148, 206)
        )
        pygame.draw.rect(
            self.screen, password_bg_color, (300, 255, 300, 40), border_radius=5
        )

        password_display = "*" * len(self.password_text)
        password_text = self.font.render(password_display, True, (220, 220, 220))
        self.screen.blit(password_text, (310, 260))

        # Сообщение
        if self.auth_message:
            message_color = (
                (198, 120, 121) if self.auth_state == "failed" else (220, 220, 220)
            )
            message = self.font.render(self.auth_message, True, message_color)
            self.screen.blit(
                message, (self.screen_width // 2 - message.get_width() // 2, 320)
            )

        # Подсказки
        hints = [
            "Enter: Войти / Переключить поле",
            "Tab: Переключить поле",
            "Ctrl+R: Регистрация",
        ]

        for i, hint in enumerate(hints):
            hint_text = self.small_font.render(hint, True, (150, 150, 150))
            self.screen.blit(
                hint_text,
                (self.screen_width // 2 - hint_text.get_width() // 2, 370 + i * 25),
            )

    def draw_player(
        self,
        x,
        y,
        width,
        height,
        color,
        health=100,
        max_health=100,
        is_current_player=False,
    ):
        """Отрисовка игрока с health bar"""
        color_tuple = self.parse_color(color)

        # Рисуем прямоугольник игрока
        rect = pygame.Rect(x - width / 2, y - height / 2, width, height)
        pygame.draw.rect(self.screen, color_tuple, rect)

        # Health bar
        if max_health > 0:
            health_width = (width * health) / max_health
            health_rect = pygame.Rect(
                x - width / 2, y - height / 2 - 10, health_width, 5
            )
            background_rect = pygame.Rect(x - width / 2, y - height / 2 - 10, width, 5)

            pygame.draw.rect(
                self.screen, self.colors["health_background"], background_rect
            )
            pygame.draw.rect(self.screen, self.colors["health_bar"], health_rect)

        if is_current_player:
            # Обводка для текущего игрока
            pygame.draw.rect(self.screen, (0, 0, 139), rect, 3)  # Темно-синяя обводка

            # Текст с ID над игроком
            if self.player_id:
                text = self.small_font.render(
                    f"Вы ({self.player_id})", True, self.colors["text"]
                )
                text_rect = text.get_rect(center=(x, y - height / 2 - 20))
                self.screen.blit(text, text_rect)

    def draw_view_distance(self):
        """Отрисовка зоны видимости"""
        center = (int(self.player.position.x), int(self.player.position.y))
        radius = 300

        # Создаем поверхность с альфа-каналом для прозрачности
        view_surface = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
        pygame.draw.circle(view_surface, (86, 156, 214, 20), (radius, radius), radius)
        pygame.draw.circle(
            view_surface, (86, 156, 214, 80), (radius, radius), radius, 2
        )

        # Рисуем пунктирную линию (имитация)
        for angle in range(0, 360, 15):
            rad_angle = math.radians(angle)
            start_x = radius + (radius - 5) * math.cos(rad_angle)
            start_y = radius + (radius - 5) * math.sin(rad_angle)
            end_x = radius + radius * math.cos(rad_angle)
            end_y = radius + radius * math.sin(rad_angle)
            pygame.draw.line(
                view_surface, (86, 156, 214, 120), (start_x, start_y), (end_x, end_y), 1
            )

        # Позиционируем поверхность
        self.screen.blit(view_surface, (center[0] - radius, center[1] - radius))

    def draw_ui_panel(self, x, y, width, height, title=None):
        """Рисует панель UI с закругленными углами"""
        # Фон панели
        panel_surface = pygame.Surface((width, height), pygame.SRCALPHA)
        pygame.draw.rect(
            panel_surface,
            self.colors["ui_background"],
            (0, 0, width, height),
            border_radius=10,
        )
        pygame.draw.rect(
            panel_surface,
            (100, 100, 100, 255),
            (0, 0, width, height),
            2,
            border_radius=10,
        )

        self.screen.blit(panel_surface, (x, y))

        # Заголовок
        if title:
            title_text = self.title_font.render(title, True, self.colors["text"])
            self.screen.blit(title_text, (x + 20, y + 15))

    def draw_hud(self):
        """Отрисовка HUD"""
        # Панель информации
        self.draw_ui_panel(10, 10, 250, 120)

        info_texts = [
            f"ID: {self.player_id if self.player_id else '-'}",
            f"Позиция: {int(self.player.position.x)}, {int(self.player.position.y)}",
            f"Пинг: {int(self.ping)}мс",
            f"Игроков рядом: {len(self.other_players)}",
            f"Уровень: {self.player.level}",
            f"Здоровье: {self.player.health}/{self.player.max_health}",
        ]

        for i, text in enumerate(info_texts):
            text_surface = self.small_font.render(text, True, self.colors["text"])
            self.screen.blit(text_surface, (20, 20 + i * 18))

        # Кнопки быстрого доступа
        buttons = [
            ("I - Инвентарь", 270, 10, self.show_inventory),
            ("C - Крафт", 270, 40, self.show_crafting),
            ("M - Мутации", 270, 70, self.show_mutations),
        ]

        for text, x, y, active in buttons:
            color = self.colors["button_hover"] if active else self.colors["button"]
            pygame.draw.rect(self.screen, color, (x, y, 120, 25), border_radius=5)
            text_surface = self.small_font.render(text, True, self.colors["text"])
            self.screen.blit(text_surface, (x + 10, y + 5))

    def draw_inventory(self):
        """Отрисовка инвентаря"""
        if not self.show_inventory:
            return
            
        width, height = 400, 300
        x = (self.screen_width - width) // 2
        y = (self.screen_height - height) // 2
        
        self.draw_ui_panel(x, y, width, height, "Инвентарь")
        
        # Отображаем предметы инвентаря
        # print(self.player.inventory.to_dict())
        items = self.player.inventory.items
        for i, (item_id, count) in enumerate(items.items()):
            item_text = self.font.render(f"{item_id}: {count}", True, self.colors["text"])
            self.screen.blit(item_text, (x + 20, y + 50 + i * 30))

    def get_crafting_recipe_buttons(self):
        """Возвращает список кнопок рецептов для крафта"""
        buttons = []
        if not self.show_crafting:
            return buttons

        width, height = 500, 400
        x = (self.screen_width - width) // 2
        y = (self.screen_height - height) // 2

        # Получаем доступные рецепты (в реальности от сервера)
        available_recipes = ["health_potion", "iron_sword", "neural_amplifier"]

        for i, recipe_id in enumerate(available_recipes):
            button_rect = pygame.Rect(x + 50, y + 80 + i * 50, 400, 40)
            buttons.append((button_rect, recipe_id))

        return buttons

    def draw_crafting(self):
        """Отрисовка интерфейса крафта"""
        if not self.show_crafting:
            return

        width, height = 500, 400
        x = (self.screen_width - width) // 2
        y = (self.screen_height - height) // 2

        self.draw_ui_panel(x, y, width, height, "Крафтинг")

        # Получаем кнопки рецептов
        recipe_buttons = self.get_crafting_recipe_buttons()

        for i, (button_rect, recipe_id) in enumerate(recipe_buttons):
            # Рисуем кнопку
            pygame.draw.rect(
                self.screen, self.colors["button"], button_rect, border_radius=5
            )

            # Текст рецепта
            recipe_text = self.font.render(
                f"Скрафтить: {recipe_id}", True, self.colors["text"]
            )
            self.screen.blit(recipe_text, (button_rect.x + 10, button_rect.y + 10))

    def get_mutation_buttons(self):
        """Возвращает список кнопок мутаций"""
        buttons = []
        if not self.show_mutations:
            return buttons

        width, height = 500, 400
        x = (self.screen_width - width) // 2
        y = (self.screen_height - height) // 2

        # Используем доступные мутации от сервера или заглушку
        available_mutations = getattr(
            self, "available_mutations", ["thick_skin", "night_vision", "adrenal_boost"]
        )

        for i, mutation_id in enumerate(available_mutations):
            button_rect = pygame.Rect(x + 50, y + 80 + i * 50, 400, 40)
            buttons.append((button_rect, mutation_id))

        return buttons

    def draw_mutations(self):
        """Отрисовка интерфейса мутаций"""
        if not self.show_mutations:
            return

        width, height = 500, 400
        x = (self.screen_width - width) // 2
        y = (self.screen_height - height) // 2

        self.draw_ui_panel(x, y, width, height, "Мутации")

        # Получаем кнопки мутаций
        mutation_buttons = self.get_mutation_buttons()

        for i, (button_rect, mutation_id) in enumerate(mutation_buttons):
            # Рисуем кнопку
            pygame.draw.rect(
                self.screen, self.colors["button"], button_rect, border_radius=5
            )

            # Текст мутации
            mutation_text = self.font.render(
                f"Изучить: {mutation_id}", True, self.colors["text"]
            )
            self.screen.blit(mutation_text, (button_rect.x + 10, button_rect.y + 10))

    def draw_chat(self):
        """Отрисовка чата"""
        # Панель чата
        chat_width = 300
        chat_height = 200
        chat_x = 10
        chat_y = self.screen_height - chat_height - 10

        self.draw_ui_panel(chat_x, chat_y, chat_width, chat_height, "Чат")

        # История сообщений
        for i, message in enumerate(
            self.chat_messages[-5:]
        ):  # Показываем последние 5 сообщений
            message_text = self.small_font.render(message, True, self.colors["text"])
            self.screen.blit(message_text, (chat_x + 10, chat_y + 40 + i * 20))

        # Поле ввода
        input_rect = pygame.Rect(
            chat_x + 10, chat_y + chat_height - 30, chat_width - 20, 25
        )
        pygame.draw.rect(self.screen, (60, 64, 72), input_rect, border_radius=3)

        input_text = self.small_font.render(
            self.current_chat_message + "|", True, self.colors["text"]
        )
        self.screen.blit(input_text, (input_rect.x + 5, input_rect.y + 5))

    def draw(self):
        """Основная отрисовка"""
        # Очистка экрана
        self.screen.fill(self.colors["background"])

        if self.auth_state != "authenticated":
            self.draw_auth_screen()
        else:
            # Рисуем зону видимости
            self.draw_view_distance()

            # Рисуем других игроков
            for player_data in self.other_players.values():
                self.draw_player(
                    player_data.x,
                    player_data.y,
                    player_data.width,
                    player_data.height,
                    player_data.color,
                    player_data.health,
                    player_data.max_health,
                )

            # Рисуем текущего игрока
            self.draw_player(
                self.player.position.x,
                self.player.position.y,
                self.player.size.x,
                self.player.size.y,
                self.player.color,
                self.player.health,
                self.player.max_health,
                True,
            )

            
            self.draw_hud()
            self.draw_inventory()
            self.draw_crafting()
            self.draw_mutations()
            self.draw_chat()
            
        pygame.display.flip()

    async def run(self):
        """Основной игровой цикл"""
        await self.connect_websocket()

        while self.running:
            self.handle_pygame_events()

            if self.auth_state == "authenticated":
                self.handle_keyboard_movement()

            self.draw()
            self.clock.tick(60)

            # Небольшая задержка для асинхронных задач
            await asyncio.sleep(0.001)

        if self.socket:
            await self.socket.close()
        pygame.quit()


async def main():
    client = GameClient()
    await client.run()


if __name__ == "__main__":
    asyncio.run(main())
