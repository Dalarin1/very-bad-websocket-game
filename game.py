from helper import vector2
from typing import Any
from dataclasses import dataclass
from time import time
from enum import Enum
import uuid
import json
from os import PathLike


class Zone(Enum):
    Jungle = 1
    Forest = 2
    Desert = 3
    Caves = 4
    Ruins = 5


class ObjectType(Enum):
    RESOURCE = "resource"
    CONTAINER = "container"
    CRAFTING_STATION = "crafting_station"
    DOOR = "door"
    TRAP = "trap"
    ENVIRONMENT = "environment"
    QUEST_OBJECT = "quest_object"


class InteractionType(Enum):
    HARVEST = "harvest"
    OPEN = "open"
    CRAFT = "craft"
    ACTIVATE = "activate"
    EXAMINE = "examine"
    TALK = "talk"


@dataclass
class Interaction:
    type: InteractionType
    requirements: dict[str, Any] = None
    result: dict[str, Any] = None
    cooldown: float = 0


class GameObject:
    def __init__(
        self,
        object_id: str = None,
        object_type: ObjectType = ObjectType.ENVIRONMENT,
        name: str = "Object",
        description: str = "",
        position: vector2 = None,
        size: vector2 = None,
        is_collidable: bool = True,
        is_interactable: bool = False,
        health: int = None,
        max_health: int = None,
        interactions: dict[InteractionType, Interaction] = None,
        metadata: dict[str, Any] = None,
    ):

        self.id = object_id or str(uuid.uuid4())[:8]
        self.type = object_type
        self.name = name
        self.description = description
        self.position = position or vector2(0, 0)
        self.size = size or vector2(32, 32)
        self.is_collidable = is_collidable
        self.is_interactable = is_interactable
        self.health = health
        self.max_health = max_health
        self.interactions = interactions or {}
        self.metadata = metadata or {}

        # Состояние объекта
        self.is_active = True
        self.last_interaction_time = 0

    def can_interact(self, player: "Player", interaction_type: InteractionType) -> bool:
        if not self.is_interactable or not self.is_active:
            return False

        interaction = self.interactions.get(interaction_type, None)
        if interaction is None:
            return False

        if interaction.cooldown() >= time() - self.last_interaction_time:
            return False

        if interaction.requirements:
            # TODO
            pass

        if (
            vector2(
                self.position.x + self.size.x / 2, self.position.y + self.size.y / 2
            ).get_distance(
                vector2(
                    player.position.x + player.size.x / 2,
                    player.position.y + player.size.y / 2,
                )
            )
            < 100
        ):
            return False
        return True

    def interact(self, player: "Player", interaction_type: InteractionType) -> bool:
        if not self.can_interact(player, interaction_type):
            return False

        interaction = self.interactions[interaction_type]
        self.last_interaction_time = time.time()

        # Применяем результат взаимодействия
        result = interaction.result or {}


# TODO
class WorldGenerator:
    pass


# TODO
class MapGenerator:
    pass


class GameObject:
    def __init__(
        self,
        id: str,
        name: str,
        description: str,
        position: vector2,
        size: vector2,
        type: str,
        is_colliable: bool = True,
        properties: dict = {},
    ):
        self.id = id
        self.name = name
        self.description = description

        self.position = position
        self.size = size
        self.type = type
        self.is_colliable = is_colliable
        self.properties = properties


class CraftingSystem:

    class Recipe:
        def __init__(
            self,
            id,
            name,
            output_item,
            output_quantity=1,
            craft_station=None,
            ingredients=dict(),
            required_skills=dict(),
        ):
            self.id: str = id
            self.name: str = name
            self.output_item: str = output_item
            self.output_quantity: int = output_quantity
            self.craft_station: str = craft_station
            self.ingredients: dict[str, int] = ingredients  # item_id -> quantity
            self.required_skills: dict[str, int] = required_skills  # skill -> level

    def __init__(self):
        self.craft_stations: set[str] = {
            "workbench-T1",
            "workbench-T2",
            "workbench-T3",
            "alchemyStation-T1",
            "alchemyStation-T2",
            "cyberneticsLab-T1",
            "cyberneticsLab-T2",
        }
        self.recipes: dict[str, CraftingSystem.Recipe] = dict()
        self._load_default_recipes()

    # TODO
    def _load_default_recipes(self):
        """Загружает базовые рецепты"""
        default_recipes = [
            CraftingSystem.Recipe(
                id="health_potion",
                name="Health Potion",
                output_item="health_potion",
                output_quantity=2,
                # craft_station="alchemyStation-T1",
                ingredients={"herbs": 3, "water_flask": 1},
            ),
            CraftingSystem.Recipe(
                id="iron_sword",
                name="Iron Sword",
                output_item="iron_sword",
                craft_station="workbench-T1",
                ingredients={"iron_ingot": 3, "wood": 2},
                # required_skills={"weapon_crafting": 2},
            ),
            CraftingSystem.Recipe(
                id="neural_amplifier",
                name="Neural Amplifier",
                output_item="neural_amplifier",
                craft_station="cyberneticsLab-T1",
                ingredients={"crystal": 2, "wiring": 3, "energy_cell": 1},
                # required_level=5
            ),
        ]

        for recipe in default_recipes:
            self.recipes[recipe.id] = recipe

    def load_from_json(self, filepath: str | PathLike, encoding="utf-8"):
        """Загрузка рецептов из .json - файла"""
        with open(filepath, "r", encoding=encoding) as f:
            data = json.load(f)
            for recipe_data in data.get("recipes", []):
                recipe = self.Recipe(
                    id=recipe_data["id"],
                    name=recipe_data["name"],
                    output_item=recipe_data["output_item"],
                    output_quantity=recipe_data.get("output_quantity", 1),
                    craft_station=recipe_data.get("craft_station"),
                    ingredients=recipe_data.get("ingredients", {}),
                    # required_level=recipe_data.get("required_level", 1),
                    required_skills=recipe_data.get("required_skills", {}),
                )
                self.recipes[recipe.id] = recipe

    def can_craft(self, recipe_id: str, player) -> bool:
        """Проверяет, может ли игрок скрафтить предмет"""
        # Проверка рецепта на существование в игре
        if recipe_id not in self.recipes.keys():
            raise ValueError("ERROR No such recepie: ", recipe_id)

        rcp = self.recipes[recipe_id]
        # Проверка на наличие подходящего станка рядом с игроком
        if (
            rcp.craft_station
            and rcp.craft_station not in player.closest_crafting_stations
        ):
            return False

        # TODO
        # Проверка скиллов
        # for skill in rcp.required_skills:
        #     if skill not in player.skills:
        #         return False

        # Проверяем наличие нужного количества нужных предметов
        # в инвентаре игрока
        for item_id, quantity in rcp.ingredients.items():
            if not player.inventory.has_item(item_id, quantity):
                return False

        return True

    def get_available_recipes(self, player) -> list[str]:
        """Возвращает список доступных для крафта рецептов"""
        return [
            recipe_id for recipe_id in self.recipes if self.can_craft(recipe_id, player)
        ]

    def craft(self, recipe_id, player):
        recipe = self.recipes[recipe_id]

        # Убираем ингредиенты
        for item_id, quantity in recipe.ingredients.items():
            player.inventory.remove_item(item_id, quantity)

        # Добавляем результат
        player.inventory.add_item(recipe.output_item, recipe.output_quantity)

        return True


class Mutation:
    def __init__(
        self,
        id: str,
        name: str,
        desc: str,
        is_togglable=False,
        effects: dict[str, float] = dict(),
        tier=1,
        max_level: int = 1,
        requirements: dict[str, int] = dict(),
        cost=1,
        type="bio",
        slot="chest",
        conflicts: list[str] = None,
    ):
        self.id = id
        self.name = name
        self.description = desc
        self.effects = (
            effects if isinstance(effects, dict) else dict()
        )  # and set(effects.keys()) == {'set_strength_modifier', ...}
        self.tier = tier if isinstance(tier, int) and 1 <= tier <= 5 else 1
        self.level = 1
        self.max_level = (
            max_level if isinstance(max_level, int) and max_level >= 1 else 1
        )
        self.requirements = requirements
        self.cost = cost if isinstance(cost, int) and cost >= 0 else 1
        self.type = type if type in {"bio", "psy", "cyber"} else "bio"
        self.slot = slot if slot in {"head", "arms", "legs", "chest"} else "chest"
        self.conflicts = conflicts or []
        self.is_togglable = is_togglable
        self.is_upgradable = self.max_level > 1


class MutationSystem:
    def __init__(self):
        self.mutations: dict[str, Mutation] = dict()
        self._load_default_mutations()

    def _load_default_mutations(self):
        default_mutations = [
            Mutation(
                id="thick_skin",
                name="Thick Skin",
                desc="Your skin becomes thicker, providing natural armor",
                effects={"defense_bonus": 5, "agility_penalty": -1},
                tier=1,
                max_level=3,
                requirements={"level": 2},
                cost=2,
                type="bio",
                slot="chest",
            ),
            Mutation(
                id="night_vision",
                name="Night Vision",
                desc="Enhanced eyesight in low-light conditions",
                effects={"perception_bonus": 3},
                tier=1,
                max_level=2,
                cost=1,
                type="bio",
                slot="head",
                is_togglable=True,
            ),
            Mutation(
                id="adrenal_boost",
                name="Adrenal Boost",
                desc="Temporary boost to physical capabilities",
                effects={"strength_bonus": 4, "agility_bonus": 2},
                tier=2,
                max_level=1,
                requirements={"level": 5, "strength": 12},
                cost=3,
                type="bio",
                slot="chest",
                conflicts=["neural_dampener"],
            ),
        ]
        for mutation in default_mutations:
            self.mutations[mutation.id] = mutation

    def acquire_mutation(self, player, mutation_id: str) -> bool:
        # Проверяем:
        # - Существует ли мутация
        # - Хватает ли очков мутаций
        # - Выполнены ли требования (уровень, другие мутации)
        # - Совместима ли с текущими мутациями
        # Если все ок - добавляем в player.mutations # - получение новой мутации

        if mutation_id not in self.mutations:
            return False

        mutation = self.mutations[mutation_id]

        if player.mutation_points < mutation.cost:
            return False

        if (
            "level" in mutation.requirements
            and player.level < mutation.requirements["level"]
        ):
            return False

        raw_stats = player.get_raw_stats()
        for stat, required_value in mutation.requirements.items():
            if (
                stat != "level" and raw_stats.get(stat, 0) < required_value
            ):  # Пропускаем level
                return False

        player_mutation_ids = list(player.mutations.keys())
        if any(conflict in player_mutation_ids for conflict in mutation.conflicts):
            return False

        if mutation_id in player.mutations:
            return False

        player.mutations[mutation_id] = {"level": mutation.level, "active": True}
        player.mutation_points -= mutation.cost
        return True

    def upgrade_mutation(self, player, mutation_id: str) -> bool:
        # Проверяем можно ли улучшить
        # Проверяем стоимость улучшения
        # Увеличиваем уровень мутации
        if mutation_id not in self.mutations:
            return False

        mutation = self.mutations[mutation_id]

        if (
            mutation_id not in player.mutations
            or player.mutations[mutation_id]["level"] >= mutation.max_level
        ):
            return False

        # Улучшаем мутацию
        player.mutations[mutation_id]["level"] += 1
        return True

    def toggle_mutation(self, player, mutation_id: str) -> bool:
        # Включает/выключает мутацию
        # Некоторые мутации могут быть неотключаемыми
        if (
            mutation_id not in self.mutations
            or mutation_id not in player.mutations
            or not self.mutations[mutation_id].is_togglable
        ):
            return False

        player.mutations[mutation_id]["active"] = not player.mutations[mutation_id][
            "active"
        ]
        return True

    def remove_mutation(self, player, mutation_id: str, restore_points=True) -> bool:

        if mutation_id not in self.mutations:
            return False

        # Возвращаем очки мутаций (если нужно)
        if restore_points:
            mutation_cost = self.mutations[mutation_id].cost
            player.mutation_points += mutation_cost  # Исправлена опечатка

        # Удаляем мутацию
        del player.mutations[mutation_id]
        return True

    def get_available_mutations(self, player) -> list[str]:
        """Возвращает список доступных для получения мутаций"""
        available = []

        for mutation_id, mutation in self.mutations.items():
            # Пропускаем уже имеющиеся мутации
            if mutation_id in player.mutations:
                continue

            # Проверка очков мутаций
            if player.mutation_points < mutation.cost:
                continue

            # Проверка требований уровня
            if (
                "level" in mutation.requirements
                and player.level < mutation.requirements["level"]
            ):
                continue

            # Проверка требований к характеристикам
            raw_stats = player.get_raw_stats()
            requirements_met = True
            for stat, required_value in mutation.requirements.items():
                if stat != "level" and raw_stats.get(stat, 0) < required_value:
                    requirements_met = False
                    break

            if not requirements_met:
                continue

            # Проверка конфликтов
            player_mutation_ids = list(player.mutations.keys())
            if any(conflict in player_mutation_ids for conflict in mutation.conflicts):
                continue

            available.append(mutation_id)

        return available

    def get_active_effects(self, player) -> dict[str, float]:
        """Возвращает суммарные эффекты всех активных мутаций игрока"""
        total_effects = {}

        for mutation_id, mutation_data in player.mutations.items():
            if not mutation_data["active"] or mutation_id not in self.mutations:
                continue

            mutation = self.mutations[mutation_id]
            level = mutation_data["level"]

            # Применяем эффекты мутации (можно добавить множитель уровня)
            for effect, value in mutation.effects.items():
                total_effects[effect] = total_effects.get(effect, 0) + value * level

        return total_effects

    def get_mutation_info(self, mutation_id: str) -> dict:
        """Возвращает информацию о мутации"""
        if mutation_id not in self.mutations:
            return {}

        mutation = self.mutations[mutation_id]
        return {
            "id": mutation.id,
            "name": mutation.name,
            "description": mutation.description,
            "tier": mutation.tier,
            "cost": mutation.cost,
            "requirements": mutation.requirements,
            "effects": mutation.effects,
            "max_level": mutation.max_level,
            "is_togglable": mutation.is_togglable,
        }


class Inventory:
    def __init__(self):
        self.items: dict[str, int] = dict()  # item_id -> count
        self.equipped: dict[str, str] = dict()  # slot -> item

    def add_item(self, item_id: str, count: int = 1) -> bool:
        if count <= 0 or not isinstance(count, int):
            return False
        if item_id in self.items:
            self.items[item_id] += count
        else:
            self.items[item_id] = count
        return True

    def remove_item(self, item_id: str, count: int = 1) -> bool:
        if item_id in self.items and self.items[item_id] >= count:
            self.items[item_id] -= count
            if self.items[item_id] <= 0:
                del self.items[item_id]
            return True
        return False

    def has_item(self, item_id: str, count: int = 1) -> bool:
        return self.items.get(item_id, 0) >= count

    def to_dict(self):
        return {"items": self.items, "equipped": self.equipped}


class Player:
    def __init__(
        self,
        pid: str,
        health=100,
        max_health=100,
        concentration: float = 1.0,
        position: vector2 = vector2(0, 0),
        size: vector2 = vector2(0, 0),
        color: str = "red",
        level: int = 1,
        experience: int = 0,
        mutation_points: int = 3,
    ):
        self.pid: str = pid
        self.health: int = health
        self.max_health: int = max_health
        self.concentration: float = concentration
        self.position: vector2 = position
        self.size: vector2 = size
        self.color: str = color
        self.level: int = level
        self.experience: int = experience
        self.mutation_points: int = mutation_points

        # Системы
        self.inventory: Inventory = Inventory()
        self.mutations: dict[str, dict] = (
            {}
        )  # mutation_id -> {level: int, active: bool}
        self.known_recipes: set[str] = set()
        self.closest_crafting_stations: list[str] = []

        # Статы
        self.stats: dict[str, float] = {
            "strength": 10,
            "agility": 10,
            "intelligence": 10,
            "willpower": 10,
            "perception": 10,
        }
        self.skills: set[str] = set()

    def get_raw_stats(self):
        return self.stats.copy()

    def get_stats(self, mutation_system: MutationSystem = None) -> dict[str, float]:
        """Возвращает статы с учетом эффектов мутаций"""
        base_stats = self.get_raw_stats()

        if mutation_system:
            mutation_effects = mutation_system.get_active_effects(self)
            # Применяем эффекты мутаций к базовым статам
            for effect, value in mutation_effects.items():
                # Обрабатываем разные типы эффектов
                if effect.endswith("_bonus"):
                    stat_name = effect.replace("_bonus", "")
                    base_stats[stat_name] = base_stats.get(stat_name, 0) + value
                elif effect.endswith("_penalty"):
                    stat_name = effect.replace("_penalty", "")
                    base_stats[stat_name] = base_stats.get(stat_name, 0) + value
                elif effect == "defense_bonus":
                    # Специальный эффект - не относится к базовым статам
                    pass

        return base_stats

    def to_dict(self):
        return {
            "id": self.pid,
            "level": self.level,
            "exprerince": self.experience,
            "health": self.health,
            "max_health": self.max_health,
            "position": {"x": self.position.x, "y": self.position.y},
            "inventory": self.inventory.to_dict(),
            "mutations": self.mutations,
            "stats": self.stats,
            "color": self.color,
            "size": {"x": self.size.x, "y": self.size.y},
        }
