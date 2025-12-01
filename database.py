import mysql.connector
from mysql.connector import Error
from config import Config

class Database:
    def __init__(self):
        self.config = {
            'host': Config.DB_HOST,
            'user': Config.DB_USER,
            'password': Config.DB_PASSWORD,
            'database': Config.DB_NAME
        }
        self.connection = None
        self.connect()
    
    def connect(self):
        """Установка соединения с базой данных"""
        try:
            self.connection = mysql.connector.connect(**self.config)
            print("✅ Успешное подключение к базе данных")
        except Error as e:
            print(f"❌ Ошибка подключения: {e}")
    
    def execute_query(self, query, params=None):
        """Выполнение запроса с возвратом результата"""
        try:
            cursor = self.connection.cursor(dictionary=True)
            cursor.execute(query, params or ())
            result = cursor.fetchall()
            cursor.close()
            return result
        except Error as e:
            print(f"❌ Ошибка запроса: {e}")
            return None
    
    def execute_insert(self, query, params=None):
        """Выполнение INSERT/UPDATE/DELETE запроса"""
        try:
            cursor = self.connection.cursor()
            cursor.execute(query, params or ())
            self.connection.commit()
            return cursor.rowcount
        except Error as e:
            print(f"❌ Ошибка выполнения запроса: {e}")
            self.connection.rollback()
            return None

    def execute_insert_return_id(self, query, params=None):
        """Выполнение INSERT запроса с возвратом ID"""
        try:
            cursor = self.connection.cursor()
            cursor.execute(query, params or ())
            self.connection.commit()
            return cursor.lastrowid
        except Error as e:
            print(f"❌ Ошибка выполнения запроса: {e}")
            self.connection.rollback()
            return None

    # Пользователи
    def create_user(self, user_id, username):
        """Создание нового пользователя"""
        query = """
        INSERT IGNORE INTO users (user_id, username) 
        VALUES (%s, %s)
        """
        return self.execute_insert(query, (user_id, username))
    
    # Списки покупок
    def create_shopping_list(self, list_name, creator_id):
        """Создание нового списка покупок"""
        print(f"🆕 Создание списка: '{list_name}' для пользователя {creator_id}")
        
        query = """
        INSERT INTO shopping_list (list_name) 
        VALUES (%s)
        """
        list_id = self.execute_insert_return_id(query, (list_name,))
        
        print(f"📝 Результат создания списка: ID = {list_id}")
        
        if list_id:
            # Добавляем создателя как участника
            member_result = self.add_list_member(list_id, creator_id)
            print(f"👤 Добавление создателя в список: {member_result}")
            return list_id
        
        return None
    
    def add_list_member(self, list_id, user_id):
        """Добавление участника в список"""
        query = """
        INSERT IGNORE INTO list_members (list_id, user_id) 
        VALUES (%s, %s)
        """
        return self.execute_insert(query, (list_id, user_id))
    
    def get_user_lists(self, user_id):
        """Получение всех списков пользователя"""
        query = """
        SELECT sl.list_id, sl.list_name, 
               COUNT(li.item_id) as item_count,
               SUM(CASE WHEN li.status = 'active' THEN 1 ELSE 0 END) as active_count
        FROM shopping_list sl
        JOIN list_members lm ON sl.list_id = lm.list_id
        LEFT JOIN list_items li ON sl.list_id = li.list_id
        WHERE lm.user_id = %s
        GROUP BY sl.list_id, sl.list_name
        ORDER BY sl.list_id DESC
        """
        return self.execute_query(query, (user_id,))
    
    def get_list_by_id(self, list_id):
        """Получение списка по ID"""
        query = "SELECT * FROM shopping_list WHERE list_id = %s"
        result = self.execute_query(query, (list_id,))
        return result[0] if result else None
    
    def get_active_user_list(self, user_id):
        """Полновление активного списка пользователя (последний созданный)"""
        query = """
        SELECT sl.list_id, sl.list_name
        FROM shopping_list sl
        JOIN list_members lm ON sl.list_id = lm.list_id
        WHERE lm.user_id = %s
        ORDER BY sl.list_id DESC
        LIMIT 1
        """
        result = self.execute_query(query, (user_id,))
        return result[0] if result else None
    
    # Товары
    def add_product(self, product_name):
        """Добавление нового товара"""
        try:
            # Сначала проверяем, существует ли товар
            check_query = "SELECT product_id FROM products WHERE product_name = %s"
            existing = self.execute_query(check_query, (product_name,))
            
            if existing:
                return existing[0]['product_id']
            
            # Если не существует, добавляем
            query = "INSERT INTO products (product_name) VALUES (%s)"
            product_id = self.execute_insert_return_id(query, (product_name,))
            
            if product_id:
                return product_id
            else:
                # Если вставка не удалась, снова проверяем (на случай параллельного добавления)
                existing = self.execute_query(check_query, (product_name,))
                return existing[0]['product_id'] if existing else None
                
        except Exception as e:
            print(f"❌ Ошибка при добавлении продукта '{product_name}': {e}")
            # Пробуем получить существующий ID
            check_query = "SELECT product_id FROM products WHERE product_name = %s"
            existing = self.execute_query(check_query, (product_name,))
            return existing[0]['product_id'] if existing else None
    
    # Элементы списка
    def add_list_item(self, list_id, product_name, quantity=None, unit=None):
        """Добавление товара в список"""
        try:
            # Сначала добавляем/получаем продукт
            product_id = self.add_product(product_name)
            
            if not product_id:
                print(f"❌ Не удалось получить product_id для: '{product_name}'")
                return None
            
            query = """
            INSERT INTO list_items (list_id, product_id, quantity, unit, status) 
            VALUES (%s, %s, %s, %s, 'active')
            """
            return self.execute_insert_return_id(query, (list_id, product_id, quantity, unit))
        except Exception as e:
            print(f"❌ Ошибка при добавлении товара '{product_name}': {e}")
            return None
    
    def add_list_items_bulk(self, list_id, items_data):
        """Добавление нескольких товаров в список"""
        print(f"📦 Добавление {len(items_data)} товаров в список {list_id}")
        results = []
        for i, item in enumerate(items_data):
            print(f"  {i+1}. '{item['product_name']}' - {item.get('quantity')} {item.get('unit')}")
            item_id = self.add_list_item(
                list_id, 
                item['product_name'], 
                item.get('quantity'), 
                item.get('unit')
            )
            print(f"     Результат: {'✅' if item_id else '❌'} (ID: {item_id})")
            if item_id:
                results.append({
                    'product_name': item['product_name'],
                    'quantity': item.get('quantity'),
                    'unit': item.get('unit'),
                    'success': True
                })
            else:
                results.append({
                    'product_name': item['product_name'],
                    'success': False
                })
        print(f"📊 Итог: {sum(1 for r in results if r['success'])}/{len(results)} успешно")
        return results
    
    def get_list_items(self, list_id, status=None):
        """Получение товаров списка"""
        query = """
        SELECT li.item_id, p.product_name, li.quantity, li.unit, li.status, li.added_at
        FROM list_items li
        JOIN products p ON li.product_id = p.product_id
        WHERE li.list_id = %s
        """
        if status:
            query += " AND li.status = %s ORDER BY li.added_at DESC"
            return self.execute_query(query, (list_id, status))
        query += " ORDER BY li.status, li.added_at DESC"
        return self.execute_query(query, (list_id,))
    
    def update_item_status(self, item_id, status):
        """Обновление статуса товара"""
        query = "UPDATE list_items SET status = %s WHERE item_id = %s"
        return self.execute_insert(query, (status, item_id))
    
    def clear_completed_items(self, list_id):
        """Очистка завершенных товаров"""
        query = "DELETE FROM list_items WHERE list_id = %s AND status = 'completed'"
        return self.execute_insert(query, (list_id,))
    
    def close(self):
        """Закрытие соединения"""
        if self.connection:
            self.connection.close()
