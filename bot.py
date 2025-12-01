import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ContextTypes, ConversationHandler, filters
)

from config import Config
from database import Database
from text_parser import TextParser

# Состояния для ConversationHandler
ADD_ITEMS = 1

class ShoppingBot:
    def __init__(self):
        self.db = Database()
        self.parser = TextParser()
        self.setup_logging()
    
    def setup_logging(self):
        logging.basicConfig(
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            level=logging.INFO
        )
    
    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработчик команды /start"""
        user = update.effective_user
        user_id = user.id
        username = user.username or user.first_name
        
        # Регистрируем пользователя
        self.db.create_user(user_id, username)
        
        keyboard = [
            [InlineKeyboardButton("📋 Мои списки", callback_data="my_lists")],
            [InlineKeyboardButton("➕ Новый список", callback_data="new_list")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.message.reply_text(
            Config.WELCOME_MESSAGE,
            reply_markup=reply_markup
        )
    
    async def show_my_lists(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Показать списки пользователя"""
        query = update.callback_query
        await query.answer()
        
        user_id = query.from_user.id
        lists = self.db.get_user_lists(user_id)
        
        if not lists:
            await query.edit_message_text(
                "У вас пока нет списков покупок.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("➕ Создать первый список", callback_data="new_list")],
                    [InlineKeyboardButton("🔙 Назад", callback_data="main_menu")]
                ])
            )
            return
        
        keyboard = []
        for list_item in lists:
            # Изменяем отображение: (куплено/всего) вместо (активные/всего)
            completed_count = list_item['item_count'] - list_item['active_count']
            text = f"{list_item['list_name']} ({completed_count}/{list_item['item_count']})"
            keyboard.append([InlineKeyboardButton(text, callback_data=f"list_{list_item['list_id']}_0")])
        
        keyboard.append([InlineKeyboardButton("➕ Новый список", callback_data="new_list")])
        keyboard.append([InlineKeyboardButton("🔙 Назад", callback_data="main_menu")])
        
        await query.edit_message_text(
            "📋 Ваши списки покупок:",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    
    async def new_list_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Начало создания нового списка"""
        query = update.callback_query
        await query.answer()
        
        # Сохраняем состояние создания списка
        context.user_data['creating_list'] = True
        
        await query.edit_message_text(
            "Введите название для нового списка:",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("❌ Отмена", callback_data="main_menu")]
            ])
        )
    
    async def handle_text_input(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработка текстового ввода"""
        user_id = update.effective_user.id
        text = update.message.text
        
        # Если пользователь создает список
        if context.user_data.get('creating_list'):
            list_name = text.strip()
            
            if not list_name:
                await update.message.reply_text(
                    "❌ Название списка не может быть пустым. Введите название:",
                    reply_markup=InlineKeyboardMarkup([
                        [InlineKeyboardButton("❌ Отмена", callback_data="main_menu")]
                    ])
                )
                return
            
            # Создаем список
            list_id = self.db.create_shopping_list(list_name, user_id)
            
            if list_id:
                # Проверяем, что список действительно создался
                list_info = self.db.get_list_by_id(list_id)
                if list_info:
                    # Очищаем состояние
                    context.user_data['creating_list'] = False
                    
                    await update.message.reply_text(
                        f"✅ Список *'{list_name}'* успешно создан!",
                        parse_mode='Markdown',
                        reply_markup=InlineKeyboardMarkup([
                            [InlineKeyboardButton("📋 Посмотреть список", callback_data=f"list_{list_id}_0")],
                            [InlineKeyboardButton("📋 Мои списки", callback_data="my_lists")]
                        ])
                    )
                else:
                    await update.message.reply_text(
                        "❌ Ошибка: список создан, но не найден в базе.",
                        reply_markup=InlineKeyboardMarkup([
                            [InlineKeyboardButton("📋 Мои списки", callback_data="my_lists")]
                        ])
                    )
            else:
                await update.message.reply_text(
                    "❌ Ошибка при создании списка.",
                    reply_markup=InlineKeyboardMarkup([
                        [InlineKeyboardButton("📋 Мои списки", callback_data="my_lists")]
                    ])
                )
            
            # Очищаем состояние в любом случае
            context.user_data['creating_list'] = False
            return
        
        # Если это не создание списка, проверяем активный список для добавления товаров
        active_list = self.db.get_active_user_list(user_id)
        
        if not active_list:
            await update.message.reply_text(
                "❌ У вас нет активного списка. Сначала создайте список:",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("➕ Создать список", callback_data="new_list")]
                ])
            )
            return
        
        # Парсим товары из текста
        items_data = self.parser.parse_shopping_items(text)
        
        if not items_data:
            await update.message.reply_text(
                "❌ Не удалось распознать товары. Используйте формат:\n"
                "молоко 2л\nяйца 10шт\nхлеб 1 булка"
            )
            return
        
        # Добавляем товары в активный список
        results = self.db.add_list_items_bulk(active_list['list_id'], items_data)
        
        # Формируем ответ
        success_count = sum(1 for r in results if r['success'])
        failed_items = [r['product_name'] for r in results if not r['success']]
        
        message = f"✅ Добавлено {success_count} товаров в список '{active_list['list_name']}'"
        
        if failed_items:
            message += f"\n❌ Не удалось добавить: {', '.join(failed_items[:3])}"
            if len(failed_items) > 3:
                message += f" и ещё {len(failed_items) - 3}"
        
        keyboard = [
            [InlineKeyboardButton("📋 Посмотреть список", callback_data=f"list_{active_list['list_id']}_0")],
            [InlineKeyboardButton("📋 Мои списки", callback_data="my_lists")]
        ]
        
        await update.message.reply_text(
            message,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    
    async def show_list(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Показать конкретный список"""
        query = update.callback_query
        await query.answer()
        
        # Получаем list_id и page из callback_data
        data_parts = query.data.split('_')
        list_id = int(data_parts[1])
        page = int(data_parts[2]) if len(data_parts) > 2 else 0
        
        items = self.db.get_list_items(list_id)
        list_info = self.db.get_list_by_id(list_id)
        
        if not list_info:
            await query.edit_message_text(
                "❌ Список не найден",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("📋 Мои списки", callback_data="my_lists")]
                ])
            )
            return
            
        await self.show_list_from_data(query, list_info, items, page)
    
    async def show_list_from_data(self, query, list_info, items, page=0):
        """Показать список с готовыми данными"""
        ITEMS_PER_PAGE = 5
        
        # Фильтруем только активные товары для кнопок
        active_items = [item for item in items if item['status'] == 'active']
        total_pages = (len(active_items) + ITEMS_PER_PAGE - 1) // ITEMS_PER_PAGE
        
        # Если страница выходит за пределы, возвращаемся на первую
        if page >= total_pages:
            page = 0
        if page < 0:
            page = total_pages - 1
        
        # Получаем товары для текущей страницы
        start_idx = page * ITEMS_PER_PAGE
        end_idx = start_idx + ITEMS_PER_PAGE
        page_items = active_items[start_idx:end_idx]
        
        if not items:
            message = f"📋 *{list_info['list_name']}*\n\nСписок пуст."
            keyboard = [
                [InlineKeyboardButton("➕ Добавить товары", callback_data=f"add_items_{list_info['list_id']}")],
                [InlineKeyboardButton("🔙 Назад к спискам", callback_data="my_lists")],
                [InlineKeyboardButton("🗑️ Удалить список", callback_data=f"delete_list_{list_info['list_id']}")]
            ]
        else:
            message = f"📋 *{list_info['list_name']}*\n\n"
            message += self.parser.format_items_for_display(items)
            
            # Добавляем информацию о странице если есть пагинация
            if total_pages > 1:
                message += f"\n📄 Страница {page + 1} из {total_pages}"
            
            keyboard = []
            
            # Кнопки для активных товаров текущей страницы
            for item in page_items:
                keyboard.append([
                    InlineKeyboardButton(
                        f"✅ {item['product_name']}", 
                        callback_data=f"complete_{item['item_id']}"
                    )
                ])
            
            # Кнопки пагинации если нужно
            navigation_buttons = []
            if total_pages > 1:
                if page > 0:
                    navigation_buttons.append(InlineKeyboardButton("⬅️ Назад", callback_data=f"list_{list_info['list_id']}_{page - 1}"))
                if page < total_pages - 1:
                    navigation_buttons.append(InlineKeyboardButton("Вперед ➡️", callback_data=f"list_{list_info['list_id']}_{page + 1}"))
                
                if navigation_buttons:
                    keyboard.append(navigation_buttons)
            
            keyboard.extend([
                [InlineKeyboardButton("➕ Добавить товары", callback_data=f"add_items_{list_info['list_id']}")],
                [InlineKeyboardButton("🔙 Назад к спискам", callback_data="my_lists")],
                [InlineKeyboardButton("🗑️ Удалить список", callback_data=f"delete_list_{list_info['list_id']}")]
            ])
        
        await query.edit_message_text(
            message,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode='Markdown'
        )
    
    async def add_items_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Начало добавления товаров"""
        query = update.callback_query
        await query.answer()
        
        list_id = int(query.data.split('_')[2])
        context.user_data['current_list'] = list_id
        
        await query.edit_message_text(
            "📝 *Добавление товаров*\n\n"
            "Введите товары в формате:\n"
            "• молоко 2л\n"
            "• яйца 10шт\n" 
            "• хлеб 1 булка\n"
            "• сыр 300 г\n\n"
            "Каждый товар с новой строки:",
            parse_mode='Markdown'
        )
        return ADD_ITEMS
    
    async def add_items_process(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработка добавления товаров"""
        list_id = context.user_data['current_list']
        text = update.message.text
        
        # Парсим товары из текста
        items_data = self.parser.parse_shopping_items(text)
        
        if not items_data:
            await update.message.reply_text(
                "❌ Не удалось распознать товары. Используйте формат:\n"
                "молоко 2л\nяйца 10шт\nхлеб 1 булка\n\n"
                "Попробуйте еще раз:"
            )
            return ADD_ITEMS
        
        # Добавляем товары в список
        results = self.db.add_list_items_bulk(list_id, items_data)
        
        # Формируем ответ
        success_count = sum(1 for r in results if r['success'])
        failed_items = [r['product_name'] for r in results if not r['success']]
        
        message = f"✅ Добавлено {success_count} товаров"
        
        if failed_items:
            message += f"\n❌ Не удалось добавить: {', '.join(failed_items[:3])}"
            if len(failed_items) > 3:
                message += f" и ещё {len(failed_items) - 3}"
        
        list_info = self.db.get_list_by_id(list_id)
        
        keyboard = [
            [InlineKeyboardButton("📋 Посмотреть список", callback_data=f"list_{list_id}_0")],
            [InlineKeyboardButton("➕ Добавить ещё товары", callback_data=f"add_items_{list_id}")],
            [InlineKeyboardButton("📋 Мои списки", callback_data="my_lists")]
        ]
        
        await update.message.reply_text(
            message,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        return ConversationHandler.END
    
    async def complete_item(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Отметить товар как купленный"""
        query = update.callback_query
        await query.answer()
        
        item_id = int(query.data.split('_')[1])
        success = self.db.update_item_status(item_id, 'completed')
        
        if success:
            # Получаем list_id для возврата к списку
            items = self.db.execute_query("SELECT list_id FROM list_items WHERE item_id = %s", (item_id,))
            if items:
                list_id = items[0]['list_id']
                # Обновляем сообщение со списком
                items_data = self.db.get_list_items(list_id)
                list_info = self.db.get_list_by_id(list_id)
                
                if not list_info:
                    await query.edit_message_text(
                        "❌ Список не найден",
                        reply_markup=InlineKeyboardMarkup([
                            [InlineKeyboardButton("📋 Мои списки", callback_data="my_lists")]
                        ])
                    )
                    return
                    
                # Показываем обновленный список (на первой странице)
                await self.show_list_from_data(query, list_info, items_data, 0)
        else:
            await query.edit_message_text("❌ Ошибка при обновлении товара.")
    
    async def clear_completed(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Очистить завершенные товары"""
        query = update.callback_query
        await query.answer()
        
        list_id = int(query.data.split('_')[2])
        success = self.db.clear_completed_items(list_id)
        
        if success:
            await query.edit_message_text(
                "✅ Завершенные товары очищены!",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("📋 Вернуться к списку", callback_data=f"list_{list_id}_0")],
                    [InlineKeyboardButton("📋 Мои списки", callback_data="my_lists")]
                ])
            )
        else:
            await query.edit_message_text("❌ Ошибка при очистке товаров.")
    
    async def delete_list(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Удалить список"""
        query = update.callback_query
        await query.answer()
        
        list_id = int(query.data.split('_')[2])
        list_info = self.db.get_list_by_id(list_id)
        
        if not list_info:
            await query.edit_message_text(
                "❌ Список не найден",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("📋 Мои списки", callback_data="my_lists")]
                ])
            )
            return
        
        # Удаляем список (каскадно удалятся все связанные записи)
        success = self.db.execute_insert("DELETE FROM shopping_list WHERE list_id = %s", (list_id,))
        
        if success:
            await query.edit_message_text(
                f"✅ Список '{list_info['list_name']}' удален!",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("📋 Мои списки", callback_data="my_lists")],
                    [InlineKeyboardButton("➕ Новый список", callback_data="new_list")],
                    [InlineKeyboardButton("🔙 Главное меню", callback_data="main_menu")]
                ])
            )
        else:
            await query.edit_message_text(
                "❌ Ошибка при удалении списка.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("📋 Мои списки", callback_data="my_lists")],
                    [InlineKeyboardButton("🔙 Главное меню", callback_data="main_menu")]
                ])
            )
    
    async def main_menu(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Главное меню"""
        query = update.callback_query
        await query.answer()
        
        # Очищаем все состояния
        context.user_data.clear()
        
        keyboard = [
            [InlineKeyboardButton("📋 Мои списки", callback_data="my_lists")],
            [InlineKeyboardButton("➕ Новый список", callback_data="new_list")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.edit_message_text(
            Config.WELCOME_MESSAGE,
            reply_markup=reply_markup
        )
    
    async def cancel(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Отмена операции"""
        # Очищаем все состояния
        context.user_data.clear()
        
        await update.message.reply_text(
            "Операция отменена.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("📋 Главное меню", callback_data="main_menu")]
            ])
        )
        return ConversationHandler.END
    
    def setup_handlers(self, application):
        """Настройка обработчиков"""
        # Базовые команды
        application.add_handler(CommandHandler("start", self.start))
        
        # Обработчики callback-запросов
        application.add_handler(CallbackQueryHandler(self.show_my_lists, pattern="^my_lists$"))
        application.add_handler(CallbackQueryHandler(self.show_list, pattern="^list_"))
        application.add_handler(CallbackQueryHandler(self.complete_item, pattern="^complete_"))
        application.add_handler(CallbackQueryHandler(self.delete_list, pattern="^delete_list_"))
        application.add_handler(CallbackQueryHandler(self.main_menu, pattern="^main_menu$"))
        application.add_handler(CallbackQueryHandler(self.new_list_start, pattern="^new_list$"))
        application.add_handler(CallbackQueryHandler(self.add_items_start, pattern="^add_items_"))
        
        # Обработчик текстовых сообщений (для создания списков и добавления товаров)
        application.add_handler(MessageHandler(
            filters.TEXT & ~filters.COMMAND, 
            self.handle_text_input
        ))
        
        # Conversation для добавления товаров (через кнопку)
        items_conv_handler = ConversationHandler(
            entry_points=[CallbackQueryHandler(self.add_items_start, pattern="^add_items_")],
            states={
                ADD_ITEMS: [MessageHandler(filters.TEXT & ~filters.COMMAND, self.add_items_process)]
            },
            fallbacks=[CommandHandler("cancel", self.cancel)]
        )
        application.add_handler(items_conv_handler)
    
    async def error_handler(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработчик ошибок"""
        logging.error(f"Ошибка: {context.error}", exc_info=context.error)
        
        if update and update.effective_message:
            await update.effective_message.reply_text(
                "❌ Произошла ошибка. Попробуйте еще раз.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("📋 Главное меню", callback_data="main_menu")]
                ])
            )

def main():
    """Основная функция запуска бота"""
    bot = ShoppingBot()
    
    application = Application.builder().token(Config.BOT_TOKEN).build()
    
    bot.setup_handlers(application)
    application.add_error_handler(bot.error_handler)
    
    print("🛒 Бот для списков покупок запущен...")
    print("⏹️  Для остановки нажмите Ctrl+C")
    
    try:
        application.run_polling()
    except KeyboardInterrupt:
        print("\n🛑 Бот остановлен")
    finally:
        bot.db.close()

if __name__ == '__main__':
    main()
