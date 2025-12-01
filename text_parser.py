import re

class TextParser:
    @staticmethod
    def parse_shopping_items(text):
        """
        Парсит текст с товарами в формате:
        молоко 2л
        сыр
        вино
        English
        """
        items = []
        lines = text.strip().split('\n')
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
                
            # Удаляем маркеры списка (•, -, * и т.д.)
            line = re.sub(r'^[•\-\*\+]\s*', '', line)
            
            # Пробуем разные паттерны парсинга
            # Паттерн 1: "название количество единица"
            match1 = re.match(r'^([^0-9]+?)\s+(\d+)\s*([a-zA-Zа-яА-ЯёЁ]*)$', line, re.IGNORECASE)
            
            if match1:
                product_name = match1.group(1).strip()
                quantity = int(match1.group(2))
                unit = match1.group(3).strip() or 'шт'
                
                items.append({
                    'product_name': product_name,
                    'quantity': quantity,
                    'unit': unit
                })
                continue
                
            # Паттерн 2: "название количество" (без единицы)
            match2 = re.match(r'^([^0-9]+?)\s+(\d+)$', line, re.IGNORECASE)
            
            if match2:
                product_name = match2.group(1).strip()
                quantity = int(match2.group(2))
                
                items.append({
                    'product_name': product_name,
                    'quantity': quantity,
                    'unit': 'шт'
                })
                continue
            
            # Паттерн 3: просто название товара
            if line:
                items.append({
                    'product_name': line,
                    'quantity': None,
                    'unit': None
                })
        
        return items

    @staticmethod
    def format_items_for_display(items):
        """Форматирует список товаров для отображения"""
        if not items:
            return "Список пуст"
        
        text = ""
        active_items = [item for item in items if item['status'] == 'active']
        completed_items = [item for item in items if item['status'] == 'completed']
        
        if active_items:
            text += "🛍️ *Нужно купить:*\n"
            for i, item in enumerate(active_items, 1):
                if item['quantity'] is not None and item['unit']:
                    text += f"{i}. {item['product_name']} {item['quantity']} {item['unit']}\n"
                elif item['quantity'] is not None:
                    text += f"{i}. {item['product_name']} {item['quantity']} шт\n"
                else:
                    text += f"{i}. {item['product_name']}\n"
        
        if completed_items:
            text += "\n✅ *Куплено:*\n"
            for item in completed_items:
                if item['quantity'] is not None and item['unit']:
                    text += f"• {item['product_name']} {item['quantity']} {item['unit']}\n"
                elif item['quantity'] is not None:
                    text += f"• {item['product_name']} {item['quantity']} шт\n"
                else:
                    text += f"• {item['product_name']}\n"
        
        return text
