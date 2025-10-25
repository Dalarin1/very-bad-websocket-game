import pytest
import json
import tempfile
import os
from game import CraftingSystem, Player, Inventory

from helper import vector2


class TestDatatypes:

    def test_vector2_init(self):
        a = vector2()
        assert a.x == 0
        assert a.y == 0

    def test_vector2_addition(self):
        a = vector2(10, 10)
        b = vector2(5, 6)

        add = a + b
        radd = 4 + a

        assert add.x == 15 and add.y == 16
        assert radd.x == radd.y == 14

        a += 4
        assert a.x == a.y == 14

        a += b
        assert a.x == 19 and a.y == 20

    def test_vector2_sub(self):
        a = vector2(10, 10)
        b = vector2(5, 6)

        sub = a - b
        rsub = 4 - a

        assert sub.x == 5 and sub.y == 4
        assert rsub.x == rsub.y == -6

        a -= 4
        assert a.x == a.y == 6

        a -= b
        assert a.x == 1 and a.y == 0

    def test_vector2_to_dict(self):
        a = vector2(100, 5.55)
        d = a.to_dict()

        assert d["x"] == 100 and d["y"] == 5.55


class TestRPGSystems:
    """Тесты, адаптированные под новую структуру кода"""

    def setup_method(self):
        """Настройка перед каждым тестом"""
        self.player = Player(pid="test_player_1", health=100)
        self.crafting_system = CraftingSystem()

        # Даем игроку стартовые предметы
        self.player.inventory.add_item("herbs", 5)
        self.player.inventory.add_item("wood", 3)
        self.player.inventory.add_item("iron_ingot", 2)
        self.player.inventory.add_item("water_flask", 1)

        # Добавляем станки крафта рядом с игроком для тестирования
        self.player.closest_crafting_stations = [
            "workbench-T1",
            "alchemyStation-T1",
            "cyberneticsLab-T1",
        ]

    def test_initial_player_state(self):
        """Тест начального состояния игрока"""
        assert self.player.health == 100
        assert self.player.max_health == 100
        assert self.player.level == 1
        assert self.player.mutation_points == 3
        assert self.player.concentration == 1.0

        # Проверяем стартовые предметы
        assert self.player.inventory.has_item("herbs", 5)
        assert self.player.inventory.has_item("wood", 3)

        # Проверяем базовые статы
        assert self.player.stats["strength"] == 10
        assert self.player.stats["agility"] == 10

    def test_health_potion_crafting_workflow(self):
        """Тест полного цикла крафта зелья здоровья"""
        # Проверяем, что рецепт доступен
        available_recipes = self.crafting_system.get_available_recipes(self.player)
        assert "health_potion" in available_recipes

        # Проверяем, что можем скрафтить
        can_craft = self.crafting_system.can_craft("health_potion", self.player)
        assert can_craft == True

        # Запоминаем начальное количество предметов
        initial_herbs = self.player.inventory.items.get("herbs", 0)
        initial_flasks = self.player.inventory.items.get("water_flask", 0)

        # Крафтим зелье
        success = self.crafting_system.craft("health_potion", self.player)
        assert success == True

        # Проверяем, что ингредиенты ушли
        assert self.player.inventory.items.get("herbs", 0) == initial_herbs - 3
        assert self.player.inventory.items.get("water_flask", 0) == initial_flasks - 1

        # Проверяем, что получили зелья
        assert self.player.inventory.has_item("health_potion", 2)

    def test_crafting_without_station(self):
        """Тест крафта без доступного станка"""
        # Убираем станки у игрока
        self.player.closest_crafting_stations = []

        # Проверяем, что не можем скрафтить предметы, требующие станок
        can_craft = self.crafting_system.can_craft("health_potion", self.player)
        assert can_craft == False

    def test_inventory_management(self):
        """Тест управления инвентарем"""
        # Добавление предметов
        self.player.inventory.add_item("test_item", 5)
        assert self.player.inventory.has_item("test_item", 5)

        # Удаление предметов
        success = self.player.inventory.remove_item("test_item", 3)
        assert success == True
        assert self.player.inventory.has_item("test_item", 2)

        # Попытка удалить больше чем есть
        success = self.player.inventory.remove_item("test_item", 5)
        assert success == False
        assert self.player.inventory.has_item(
            "test_item", 2
        )  # количество не изменилось

        # Удаление всего количества
        success = self.player.inventory.remove_item("test_item", 2)
        assert success == True
        assert "test_item" not in self.player.inventory.items

    def test_recipe_validation(self):
        """Тест валидации рецептов"""
        # Проверяем ошибку при несуществующем рецепте
        with pytest.raises(ValueError, match="ERROR No such recepie:"):
            self.crafting_system.can_craft("non_existent_recipe", self.player)

    def test_available_recipes_filtering(self):
        """Тест фильтрации доступных рецептов"""
        # Игрок имеет ресурсы только для health_potion
        self.player.inventory.items = {"herbs": 3, "water_flask": 1}

        available = self.crafting_system.get_available_recipes(self.player)
        assert "health_potion" in available
        # iron_sword не должен быть доступен - нет ресурсов
        assert "iron_sword" not in available

    def test_json_recipe_loading(self):
        """Тест загрузки рецептов из JSON файла"""
        # Создаем временный JSON файл с рецептами
        recipes_data = {
            "recipes": [
                {
                    "id": "custom_potion",
                    "name": "Custom Potion",
                    "output_item": "custom_potion",
                    "output_quantity": 1,
                    "craft_station": "alchemyStation-T1",
                    "ingredients": {"herbs": 2, "crystal": 1},
                    "required_skills": {},
                }
            ]
        }

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(recipes_data, f)
            temp_path = f.name

        try:
            # Создаем новую систему крафта и загружаем рецепты
            crafting = CraftingSystem()
            crafting.load_from_json(temp_path)

            # Проверяем, что рецепт загрузился
            assert "custom_potion" in crafting.recipes
            recipe = crafting.recipes["custom_potion"]
            assert recipe.name == "Custom Potion"
            assert recipe.output_item == "custom_potion"
            assert recipe.ingredients == {"herbs": 2, "crystal": 1}

        finally:
            os.unlink(temp_path)

    def test_player_serialization(self):
        """Тест сериализации игрока"""
        # Настраиваем игрока
        self.player.level = 5
        self.player.health = 85
        self.player.mutations.append("test_mutation")
        self.player.inventory.add_item("rare_item", 1)
        self.player.stats["strength"] = 15

        # Сериализуем
        player_data = self.player.to_dict()

        # Проверяем ключевые данные
        assert player_data["id"] == "test_player_1"
        assert player_data["level"] == 5
        assert player_data["health"] == 85
        assert player_data["max_health"] == 100
        assert "test_mutation" in player_data["mutations"]
        assert "rare_item" in player_data["inventory"]["items"]
        assert player_data["stats"]["strength"] == 15

    def test_crafting_station_requirements(self):
        """Тест требований к станциям крафта"""
        # Проверяем крафт с разными станками
        self.player.closest_crafting_stations = ["alchemyStation-T1"]
        can_craft_potion = self.crafting_system.can_craft("health_potion", self.player)
        assert can_craft_potion == True

        # Меняем станок на неподходящий
        self.player.closest_crafting_stations = ["workbench-T1"]
        can_craft_potion = self.crafting_system.can_craft("health_potion", self.player)
        assert can_craft_potion == False

    def test_multiple_crafting_operations(self):
        """Тест множественных операций крафта"""
        # Даем много ресурсов
        self.player.inventory.add_item("herbs", 10)
        self.player.inventory.add_item("water_flask", 5)

        initial_herbs = self.player.inventory.items["herbs"]
        initial_flasks = self.player.inventory.items["water_flask"]

        # Крафтим несколько раз
        craft_count = 0
        while self.crafting_system.can_craft("health_potion", self.player):
            self.crafting_system.craft("health_potion", self.player)
            craft_count += 1

        # Проверяем результаты
        expected_crafts = min(initial_herbs // 3, initial_flasks // 1)
        assert craft_count == expected_crafts
        assert self.player.inventory.has_item("health_potion", craft_count * 2)

    def test_complex_crafting_scenario(self):
        """Тест сложного сценария крафта"""
        # Подготавливаем ресурсы для neural_amplifier
        self.player.inventory.items = {"crystal": 4, "wiring": 6, "energy_cell": 2}

        # Проверяем доступность крафта
        can_craft = self.crafting_system.can_craft("neural_amplifier", self.player)
        assert can_craft == True

        # Крафтим два усилителя
        self.crafting_system.craft("neural_amplifier", self.player)
        self.crafting_system.craft("neural_amplifier", self.player)

        # Проверяем остатки ресурсов
        assert self.player.inventory.items.get("crystal") is None  # 4 - 2*2 = 0
        assert self.player.inventory.items.get("wiring") is None  # 6 - 2*3 = 0
        assert self.player.inventory.items.get("energy_cell") is None  # 2 - 2*1 = 0
        assert self.player.inventory.has_item("neural_amplifier", 2)


class TestEdgeCases:
    """Тесты граничных случаев"""

    def test_crafting_with_exact_resources(self):
        """Тест крафта при точном количестве ресурсов"""
        player = Player(pid="edge_case_player")
        player.closest_crafting_stations = ["alchemyStation-T1"]
        player.inventory.items = {"herbs": 3, "water_flask": 1}  # Точное количество

        crafting_system = CraftingSystem()
        can_craft = crafting_system.can_craft("health_potion", player)
        assert can_craft == True

        # Крафтим и проверяем, что ресурсы обнулились
        crafting_system.craft("health_potion", player)
        assert "herbs" not in player.inventory.items
        assert "water_flask" not in player.inventory.items
        assert player.inventory.has_item("health_potion", 2)

    def test_zero_quantity_handling(self):
        """Тест обработки нулевого количества"""
        player = Player(pid="zero_test_player")
        inventory = player.inventory

        # Добавление нулевого количества
        inventory.add_item("test_item", 0)
        assert "test_item" not in inventory.items  # Не должно добавляться

        # Удаление нулевого количества
        inventory.add_item("test_item", 5)
        success = inventory.remove_item("test_item", 0)
        assert success == True
        assert inventory.items["test_item"] == 5  # Количество не изменилось

    def test_negative_quantity_prevention(self):
        """Тест предотвращения отрицательного количества"""
        inventory = Inventory()
        inventory.items["test_item"] = 3

        # Попытка удалить больше чем есть
        success = inventory.remove_item("test_item", 5)
        assert success == False
        assert inventory.items["test_item"] == 3  # Количество не изменилось


class TestIntegrationScenarios:
    """Тесты интеграционных сценариев"""

    def test_full_crafting_workflow(self):
        """Тест полного рабочего процесса крафта"""
        # 1. Создаем игрока с базовыми ресурсами
        player = Player(pid="crafting_master")
        player.closest_crafting_stations = ["workbench-T1", "alchemyStation-T1"]
        player.inventory.add_item("herbs", 6)
        player.inventory.add_item("water_flask", 2)
        player.inventory.add_item("iron_ingot", 3)
        player.inventory.add_item("wood", 2)

        crafting_system = CraftingSystem()

        # 2. Проверяем доступные рецепты
        available = crafting_system.get_available_recipes(player)
        assert "health_potion" in available
        assert "iron_sword" in available

        # 3. Крафтим зелье здоровья
        crafting_system.craft("health_potion", player)
        assert player.inventory.has_item("health_potion", 2)
        assert player.inventory.has_item("herbs", 3)  # 6 - 3 = 3

        # 4. Крафтим меч
        crafting_system.craft("iron_sword", player)
        assert player.inventory.has_item("iron_sword", 1)
        assert "iron_ingot" not in player.inventory.items  # 3 - 3 = 0
        assert "wood" not in player.inventory.items  # 2 - 2 = 0

        # 5. Проверяем финальное состояние
        final_items = player.inventory.items
        assert final_items.get("herbs", 0) == 3
        assert final_items.get("health_potion", 0) == 2
        assert final_items.get("iron_sword", 0) == 1

    def test_resource_scarcity_scenario(self):
        """Тест сценария нехватки ресурсов"""
        player = Player(pid="poor_player")
        player.closest_crafting_stations = ["alchemyStation-T1"]

        # Даем недостаточно ресурсов
        player.inventory.add_item("herbs", 2)  # Нужно 3
        player.inventory.add_item("water_flask", 1)

        crafting_system = CraftingSystem()

        # Проверяем, что крафт невозможен
        can_craft = crafting_system.can_craft("health_potion", player)
        assert can_craft == False

        # Добавляем недостающий ресурс
        player.inventory.add_item("herbs", 1)

        # Теперь должен быть возможен
        can_craft = crafting_system.can_craft("health_potion", player)
        assert can_craft == True


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
