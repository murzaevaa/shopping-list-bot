import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    # Telegram Bot Token
    BOT_TOKEN = "8319498777:AAE62O14taN2Gg1UNMKWj8jBIR5gTC0SuAo"
    
    # Database configuration
    DB_HOST = os.getenv('DB_HOST', 'localhost')
    DB_USER = os.getenv('DB_USER', 'bot_user')
    DB_PASSWORD = os.getenv('DB_PASSWORD', 'bot_password123')
    DB_NAME = os.getenv('DB_NAME', 'shopping_bot')
    
    # Bot settings
    ADMIN_IDS = [123456789]  # Замените на реальные ID админов
    MAX_LIST_PER_USER = 10
    MAX_ITEMS_PER_LIST = 50
    
    # Messages
    WELCOME_MESSAGE = """🛒 Добро пожаловать в бот для списков покупок!"""
