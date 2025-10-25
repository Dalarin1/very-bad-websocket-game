import sqlite3
import json
import uuid
from typing import Optional, Any
from helper import hash_password

class BDmanager:
    def __init__(self):
        self.filename: Optional[str] = None
        self.connection: Optional[sqlite3.Connection] = None
        self.cursor: Optional[sqlite3.Cursor] = None

    def connect(self, filename: str) -> bool:
        """Устанавливает соединение с базой данных"""
        try:
            if not filename.endswith(".db"):
                filename += ".db"

            self.filename = filename
            self.connection = sqlite3.connect(filename)
            self.cursor = self.connection.cursor()

            # Включаем foreign keys
            self.cursor.execute("PRAGMA foreign_keys = ON")

            return self.initialize_database()
        except Exception as e:
            print(f"Ошибка подключения к БД: {e}")
            return False

    def close_connection(self) -> bool:
        """Закрывает соединение с базой данных"""
        try:
            if self.connection:
                self.connection.close()
            self.cursor = None
            self.connection = None
            self.filename = None
            return True
        except Exception as e:
            print(f"Ошибка закрытия соединения: {e}")
            return False

    def initialize_database(self) -> bool:
        """Инициализирует все таблицы базы данных"""
        try:
            self.cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS auth_data (
                    login TEXT PRIMARY KEY CHECK(length(login) >= 3),
                    password_hash TEXT NOT NULL,
                    player_id TEXT UNIQUE NOT NULL,
                    email TEXT UNIQUE,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_login TIMESTAMP,
                    is_active BOOLEAN DEFAULT TRUE
                )
            """
            )

            self.cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS player_data (
                    player_id TEXT PRIMARY KEY REFERENCES auth_data(player_id) ON DELETE CASCADE,
                    player_data TEXT NOT NULL,  -- Храним как JSON строку
                    last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    playtime_minutes INTEGER DEFAULT 0
                )
            """
            )

            self.create_indexes()

            self.connection.commit()
            return True

        except Exception as e:
            print(f"Ошибка инициализации БД: {e}")
            if self.connection:
                self.connection.rollback()
            return False

    def create_indexes(self) -> bool:
        """Создает необходимые индексы для оптимизации запросов"""
        try:
            indexes = [
                "CREATE INDEX IF NOT EXISTS idx_auth_player_id ON auth_data(player_id)",
                "CREATE INDEX IF NOT EXISTS idx_auth_email ON auth_data(email)",
            ]

            for index_sql in indexes:
                self.cursor.execute(index_sql)

            self.connection.commit()
            return True

        except Exception as e:
            print(f"Ошибка создания индексов: {e}")
            return False

    def backup_database(self, backup_path: str) -> bool:
        """Создает резервную копию базы данных"""
        try:
            if not self.connection:
                return False

            backup_conn = sqlite3.connect(backup_path)
            self.connection.backup(backup_conn)
            backup_conn.close()
            return True

        except Exception as e:
            print(f"Ошибка создания бэкапа: {e}")
            return False

    def create_player_account(
        self, login: str, password_hash: str, email: str = None
    ) -> tuple[bool, str]:
        """Создает новую учетную запись игрока"""
        try:
            # Проверяем доступность логина
            if not self.check_login_availability(login):
                return False, "Логин уже занят"

            # Генерируем уникальный player_id
            player_id = str(uuid.uuid4())[:8]

            # Создаем запись аутентификации
            self.cursor.execute(
                """
                INSERT INTO auth_data (login, password_hash, player_id, email)
                VALUES (?, ?, ?, ?)
            """,
                (login, password_hash, player_id, email),
            )

            # Создаем пустые игровые данные
            initial_player_data = {
                "level": 1,
                "experience": 0,
                "health": 100,
                "max_health": 100,
                "position": {"x": 400, "y": 300},
                "inventory": {},
                "mutations": {},
                "stats": {
                    "strength": 10,
                    "agility": 10,
                    "intelligence": 10,
                    "willpower": 10,
                    "perception": 10,
                },
            }

            self.cursor.execute(
                """
                INSERT INTO player_data (player_id, player_data)
                VALUES (?, ?)
            """,
                (player_id, json.dumps(initial_player_data)),
            )

            self.connection.commit()
            return True, player_id

        except Exception as e:
            print(f"Ошибка создания аккаунта: {e}")
            if self.connection:
                self.connection.rollback()
            return False, f"Ошибка создания аккаунта: {str(e)}"

    def authenticate_player(self, login: str, password_hash: str) -> tuple[bool, str]:
        """Проверяет учетные данные игрока"""
        try:
            self.cursor.execute(
                """
                SELECT player_id, password_hash, is_active 
                FROM auth_data 
                WHERE login = ? AND password_hash=?
            """,
                (login,password_hash)
            )

            result = self.cursor.fetchone()
            player_id, result_password_hash, is_active = result
            
            if not result:
                return False, "Пользователь не найден"

            if not is_active:
                return False, "Аккаунт заблокирован"

            if result_password_hash != password_hash:
                return False, "Неверный пароль"

            # Обновляем время последнего входа
            self.cursor.execute(
                """
                UPDATE auth_data 
                SET last_login = CURRENT_TIMESTAMP 
                WHERE login = ?
            """,
                (login,),
            )

            self.connection.commit()
            return True, player_id

        except Exception as e:
            print(f"Ошибка аутентификации: {e}")
            return False, f"Ошибка аутентификации: {str(e)}"

    def update_player_password(self, login: str, new_password_hash: str) -> bool:
        """Обновляет пароль игрока"""
        try:
            self.cursor.execute(
                """
                UPDATE auth_data 
                SET password_hash = ? 
                WHERE login = ?
            """,
                (new_password_hash, login),
            )

            self.connection.commit()
            return self.cursor.rowcount > 0

        except Exception as e:
            print(f"Ошибка обновления пароля: {e}")
            if self.connection:
                self.connection.rollback()
            return False

    def check_login_availability(self, login: str) -> bool:
        """Проверяет, доступен ли логин для регистрации"""
        try:
            self.cursor.execute("SELECT 1 FROM auth_data WHERE login = ?", (login,))
            return self.cursor.fetchone() is None
        except Exception as e:
            print(f"Ошибка проверки логина: {e}")
            return False

    def save_player_data(self, player_id: str, player_data: dict[str, Any]) -> bool:
        """Сохраняет игровые данные игрока"""
        try:
            self.cursor.execute(
                """
                UPDATE player_data 
                SET player_data = ?, last_updated = CURRENT_TIMESTAMP 
                WHERE player_id = ?
            """,
                (json.dumps(player_data), player_id),
            )

            self.connection.commit()
            return self.cursor.rowcount > 0

        except Exception as e:
            print(f"Ошибка сохранения данных игрока: {e}")
            if self.connection:
                self.connection.rollback()
            return False

    def load_player_data(self, player_id: str) -> Optional[dict[str, Any]]:
        """Загружает игровые данные игрока"""
        try:
            self.cursor.execute(
                """
                SELECT player_data
                FROM player_data 
                WHERE player_id = ?
            """,
                (player_id,),
            )

            result = self.cursor.fetchone()
            if result and result[0]:  # Используем индекс вместо имени столбца
                return json.loads(result[0])
            return None

        except Exception as e:
            print(f"Ошибка загрузки данных игрока: {e}")
            return None

    def delete_player_account(self, player_id: str) -> bool:
        """Полностью удаляет учетную запись и данные игрока"""
        try:
            # Каскадное удаление сработает из-за FOREIGN KEY constraints
            self.cursor.execute(
                "DELETE FROM auth_data WHERE player_id = ?", (player_id,)
            )
            self.connection.commit()
            return self.cursor.rowcount > 0

        except Exception as e:
            print(f"Ошибка удаления аккаунта: {e}")
            if self.connection:
                self.connection.rollback()
            return False

    def find_player_by_login(self, login: str) -> Optional[str]:
        """Находит player_id по логину"""
        try:
            self.cursor.execute(
                "SELECT player_id FROM auth_data WHERE login = ?", (login,)
            )
            result = self.cursor.fetchone()
            return result[0] if result else None  # Используем индекс вместо имени столбца
        except Exception as e:
            print(f"Ошибка поиска игрока: {e}")
            return None

    def execute_query(self, query: str, parameters: tuple = None) -> list[dict]:
        """Выполняет произвольный SQL запрос с параметрами"""
        try:
            if parameters:
                self.cursor.execute(query, parameters)
            else:
                self.cursor.execute(query)

            if query.strip().upper().startswith("SELECT"):
                return [dict(row) for row in self.cursor.fetchall()]
            else:
                self.connection.commit()
                return []

        except Exception as e:
            print(f"Ошибка выполнения запроса: {e}")
            if self.connection:
                self.connection.rollback()
            return []

if __name__ == "__main__":
    db = BDmanager()

    if db.connect("playerdata.db"):
        print("✅ База данных успешно подключена")

        # s, id = db.authenticate_player('admin', '65e84be33532fb784c48129675f9eff3a682b27168c0ea744b2cf58ee02337c5')
        # print(s, id)
        # s2, id2 = db.authenticate_player('test', '9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08')
        # print(s2, id2)
        
        dada = db.load_player_data('6c4a1609')
        print(dada)        
