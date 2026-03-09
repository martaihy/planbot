#!/usr/bin/env python
# -*- coding: utf-8 -*-

import os
import sys
import logging
import time
import json
from datetime import datetime
from pathlib import Path
import socket

os.environ["PYTHONHTTPSVERIFY"] = "0"
os.environ["REQUESTS_CA_BUNDLE"] = ""
os.environ["SSL_CERT_FILE"] = ""

import ssl
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
ssl._create_default_https_context = ssl._create_unverified_context

import requests
from requests.packages.urllib3.exceptions import InsecureRequestWarning
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

requests.packages.urllib3.disable_warnings(InsecureRequestWarning)

# Устанавливаем глобальные таймауты для сокетов
socket.setdefaulttimeout(180)

# Настройка сессии с повторными попытками
session = requests.Session()
session.verify = False

retry_strategy = Retry(
    total=5,
    backoff_factor=2,
    status_forcelist=[429, 500, 502, 503, 504],
)
adapter = HTTPAdapter(max_retries=retry_strategy)
session.mount("http://", adapter)
session.mount("https://", adapter)

from telebot import apihelper

apihelper.SESSION = session
apihelper.READ_TIMEOUT = 180
apihelper.CONNECT_TIMEOUT = 180

import telebot

# НАСТРОЙКИ
BOT_TOKEN = "8698755852:AAFz2EqUt5iciist5VUqyURt2vqJVHG3ZmY"
BASE_PATH = "./plant_segmentation"
INPUT_PATH = os.path.join(BASE_PATH, "data", "input")
OUTPUT_PATH = os.path.join(BASE_PATH, "data", "output")
MAX_FILE_SIZE_MB = 50

# ИНИЦИАЛИЗАЦИЯ
bot = telebot.TeleBot(BOT_TOKEN)

# Создаем необходимые папки
os.makedirs(INPUT_PATH, exist_ok=True)
os.makedirs(OUTPUT_PATH, exist_ok=True)

# Настройка логирования
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


def format_file_size(size_bytes):
    """Форматирование размера файла"""
    if size_bytes < 1024:
        return f"{size_bytes} Б"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} КБ"
    elif size_bytes < 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f} МБ"
    else:
        return f"{size_bytes / (1024 * 1024 * 1024):.1f} ГБ"


def find_json_file(input_filename):
    """Поиск JSON файла в папке output"""
    base_name = os.path.splitext(input_filename)[0]

    try:
        for file in os.listdir(OUTPUT_PATH):
            if file.startswith(base_name) and file.endswith(".json"):
                json_path = os.path.join(OUTPUT_PATH, file)
                logger.info(f"Найден JSON: {file}")
                return json_path
    except Exception as e:
        logger.error(f"Ошибка при поиске JSON: {e}")

    return None


def find_vis_file(input_filename):
    """Поиск файла визуализации в папке output"""
    base_name = os.path.splitext(input_filename)[0]
    base_name_lower = base_name.lower()

    try:
        for file in os.listdir(OUTPUT_PATH):
            file_lower = file.lower()
            if file_lower.startswith(f"vis_{base_name_lower}") and file_lower.endswith(
                (".png", ".jpg", ".jpeg")
            ):
                vis_path = os.path.join(OUTPUT_PATH, file)
                logger.info(f"Найдена визуализация: {file}")
                return vis_path
    except Exception as e:
        logger.error(f"Ошибка при поиске визуализации: {e}")

    return None


def format_results_russian(json_data):
    """Форматирование результатов на русском языке"""
    try:
        translation = {
            "image_name": "Название изображения",
            "root_length_mm": "Длина корня (мм)",
            "root_area_mm2": "Площадь корня (мм²)",
            "stem_length_mm": "Длина стебля (мм)",
            "stem_area_mm2": "Площадь стебля (мм²)",
            "leaf_count": "Количество листьев",
            "total_leaves_area_mm2": "Общая площадь листьев (мм²)",
        }

        result_text = "Результаты анализа:\n\n"

        if isinstance(json_data, dict):
            for key, value in json_data.items():
                russian_key = translation.get(key, key)
                result_text += f"{russian_key}: {value}\n"

        return result_text
    except Exception as e:
        return f"Ошибка при форматировании результатов: {e}"


def safe_send_document(chat_id, file_path, caption=""):
    """Безопасная отправка документа с повторными попытками"""
    max_retries = 3
    for attempt in range(max_retries):
        try:
            logger.info(f"Попытка {attempt + 1}/{max_retries} отправки документа")
            with open(file_path, "rb") as f:
                return bot.send_document(chat_id, f, caption=caption, timeout=180)
        except Exception as e:
            logger.warning(f"Попытка {attempt + 1}/{max_retries} не удалась: {e}")
            if attempt < max_retries - 1:
                wait_time = 2**attempt
                logger.info(f"Ожидание {wait_time} секунд")
                time.sleep(wait_time)
            else:
                logger.error(f"Все попытки отправки документа исчерпаны: {e}")
                raise


def safe_send_photo(chat_id, file_path, caption=""):
    """Безопасная отправка фото с повторными попытками"""
    max_retries = 3
    for attempt in range(max_retries):
        try:
            logger.info(f"Попытка {attempt + 1}/{max_retries} отправки фото")

            file_size = os.path.getsize(file_path) / (1024 * 1024)
            logger.info(f"Размер фото: {file_size:.2f} МБ")

            with open(file_path, "rb") as f:
                return bot.send_photo(chat_id, f, caption=caption, timeout=180)
        except Exception as e:
            logger.warning(f"Попытка {attempt + 1}/{max_retries} не удалась: {e}")
            if attempt < max_retries - 1:
                wait_time = 2**attempt
                logger.info(f"Ожидание {wait_time} секунд")
                time.sleep(wait_time)
            else:
                logger.error(f"Все попытки отправки фото исчерпаны: {e}")
                raise


@bot.message_handler(commands=["start"])
def send_welcome(message):
    welcome_text = (
        "Бот для анализа растений\n\n"
        "Загрузите изображение растения для анализа\n"
        f"Максимальный размер файла: {MAX_FILE_SIZE_MB} МБ\n\n"
        "Команды:\n"
        "/start - Приветствие\n"
        "/test - Проверка связи\n"
        "/stats - Статистика\n"
        "/help - Помощь"
    )
    bot.reply_to(message, welcome_text)


@bot.message_handler(commands=["help"])
def send_help(message):
    help_text = (
        "Как пользоваться ботом:\n\n"
        "1. Отправьте боту изображение растения\n"
        "2. Бот сохранит файл и будет ждать появления JSON\n"
        "3. Когда JSON появится, бот отправит результаты\n"
        "4. Затем бот будет искать визуализацию и отправит её\n\n"
        "Время ожидания может составлять до 2 минут"
    )
    bot.reply_to(message, help_text)


@bot.message_handler(commands=["test"])
def test_connection(message):
    """Проверка связи"""
    try:
        me = bot.get_me()
        bot.reply_to(
            message,
            f"Связь есть!\n\n"
            f"Бот: @{me.username}\n"
            f"ID: {me.id}\n\n"
            f"Папка ввода: {INPUT_PATH}\n"
            f"Папка вывода: {OUTPUT_PATH}",
        )
        logger.info(f"Тест связи от пользователя {message.from_user.id}")
    except Exception as e:
        bot.reply_to(message, f"Ошибка связи: {str(e)}")
        logger.error(f"Ошибка теста: {e}")


@bot.message_handler(commands=["stats"])
def send_stats(message):
    """Статистика"""
    try:
        input_files = [
            f
            for f in os.listdir(INPUT_PATH)
            if os.path.isfile(os.path.join(INPUT_PATH, f))
        ]
        output_files = [
            f
            for f in os.listdir(OUTPUT_PATH)
            if os.path.isfile(os.path.join(OUTPUT_PATH, f))
        ]

        input_size = sum(
            os.path.getsize(os.path.join(INPUT_PATH, f)) for f in input_files
        )
        output_size = sum(
            os.path.getsize(os.path.join(OUTPUT_PATH, f)) for f in output_files
        )

        stats_text = (
            f"Статистика:\n\n"
            f"Входные файлы:\n"
            f"  Всего: {len(input_files)}\n"
            f"  Размер: {format_file_size(input_size)}\n\n"
            f"Выходные файлы:\n"
            f"  Всего: {len(output_files)}\n"
            f"  Размер: {format_file_size(output_size)}"
        )
        bot.reply_to(message, stats_text)
    except Exception as e:
        bot.reply_to(message, f"Ошибка: {e}")


@bot.message_handler(content_types=["document", "photo"])
def handle_media(message):
    """Обработка документов и фотографий"""
    try:
        # Определяем тип медиа и получаем информацию о файле
        if message.content_type == "photo":
            file_info = bot.get_file(message.photo[-1].file_id)
            file_name = f"photo_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"
        else:  # document
            file_info = bot.get_file(message.document.file_id)
            file_name = message.document.file_name

        file_size = file_info.file_size

        # Проверка размера
        if file_size > MAX_FILE_SIZE_MB * 1024 * 1024:
            bot.reply_to(
                message, f"Файл слишком большой ({format_file_size(file_size)})"
            )
            return

        # Отправляем статус
        status_msg = bot.reply_to(message, f"Скачиваю файл: {file_name}...")

        # Скачиваем файл
        downloaded_file = bot.download_file(file_info.file_path)

        # Сохраняем в папку input
        file_path = os.path.join(INPUT_PATH, file_name)

        # Если файл уже существует, добавляем timestamp
        if os.path.exists(file_path):
            name, ext = os.path.splitext(file_name)
            file_name = f"{name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}{ext}"
            file_path = os.path.join(INPUT_PATH, file_name)

        with open(file_path, "wb") as f:
            f.write(downloaded_file)

        # Обновляем статус
        bot.edit_message_text(
            f"Файл сохранен: {file_name}\n"
            f"Размер: {format_file_size(file_size)}\n\n"
            f"Ожидание JSON файла с результатами...",
            chat_id=message.chat.id,
            message_id=status_msg.message_id,
        )

        # ========== ЭТАП 1: ОЖИДАНИЕ И ОТПРАВКА JSON ==========
        json_file = None
        max_wait_time = 60  # Максимальное время ожидания JSON в секундах
        check_interval = 2  # Проверка каждые 2 секунды

        for i in range(max_wait_time // check_interval):
            time.sleep(check_interval)
            json_file = find_json_file(file_name)

            if json_file:
                logger.info(f"Найден JSON файл: {json_file}")

                # Обновляем статус
                try:
                    bot.edit_message_text(
                        f"Найден JSON файл!\n" f"Отправка результатов...",
                        chat_id=message.chat.id,
                        message_id=status_msg.message_id,
                    )
                except:
                    pass

                # Отправляем текстовые результаты
                try:
                    with open(json_file, "r", encoding="utf-8") as f:
                        json_data = json.load(f)

                    result_text = format_results_russian(json_data)
                    bot.send_message(message.chat.id, result_text)
                    logger.info("Отправлены текстовые результаты")
                    time.sleep(1)
                except Exception as e:
                    logger.error(f"Ошибка при обработке JSON: {e}")
                    bot.send_message(message.chat.id, f"Ошибка при обработке JSON: {e}")

                # Отправляем JSON файл
                try:
                    safe_send_document(
                        message.chat.id, json_file, caption="JSON файл с результатами"
                    )
                    logger.info(f"Отправлен JSON файл")
                    time.sleep(1)
                except Exception as e:
                    logger.error(f"Ошибка при отправке JSON: {e}")
                    bot.send_message(
                        message.chat.id, f"Ошибка при отправке JSON файла: {e}"
                    )

                break  # Выходим из цикла ожидания JSON

            # Обновляем статус каждые 10 секунд
            if i % 5 == 0 and i > 0:
                try:
                    bot.edit_message_text(
                        f"Файл сохранен: {file_name}\n"
                        f"Ожидание JSON... {i*check_interval} сек",
                        chat_id=message.chat.id,
                        message_id=status_msg.message_id,
                    )
                except:
                    pass

        # Если JSON не найден
        if not json_file:
            bot.edit_message_text(
                f"JSON файл не найден в течение {max_wait_time} секунд\n"
                f"Файл сохранен в: {INPUT_PATH}",
                chat_id=message.chat.id,
                message_id=status_msg.message_id,
            )
            logger.warning(f"JSON не найден для файла: {file_name}")
            return

        # ========== ЭТАП 2: ПОИСК И ОТПРАВКА ВИЗУАЛИЗАЦИИ ==========
        bot.send_message(message.chat.id, "Поиск визуализации сегментации...")

        vis_file = None
        max_vis_wait_time = 30  # Максимальное время ожидания визуализации

        for i in range(max_vis_wait_time // check_interval):
            time.sleep(check_interval)
            vis_file = find_vis_file(file_name)

            if vis_file:
                logger.info(f"Найдена визуализация: {vis_file}")

                # Проверяем размер
                vis_size = os.path.getsize(vis_file) / (1024 * 1024)

                if vis_size > 50:
                    bot.send_message(
                        message.chat.id,
                        f"Файл визуализации слишком большой ({vis_size:.2f} МБ) для отправки",
                    )
                else:
                    try:
                        safe_send_photo(
                            message.chat.id,
                            vis_file,
                            caption="Визуализация сегментации",
                        )
                        logger.info(f"Отправлена визуализация")
                    except Exception as e:
                        logger.error(f"Ошибка при отправке визуализации: {e}")
                        bot.send_message(
                            message.chat.id,
                            f"Ошибка при отправке визуализации: {str(e)}",
                        )

                break  # Выходим из цикла после отправки

        # Если визуализация не найдена
        if not vis_file:
            bot.send_message(message.chat.id, "Визуализация сегментации не найдена")

        # Удаляем статусное сообщение
        try:
            bot.delete_message(message.chat.id, status_msg.message_id)
        except:
            pass

        logger.info(f"Обработка файла завершена: {file_name}")

    except Exception as e:
        error_msg = f"Ошибка при обработке: {str(e)}"
        logger.error(error_msg, exc_info=True)
        try:
            bot.reply_to(message, error_msg)
        except:
            pass


# ЗАПУСК
if __name__ == "__main__":
    print("=" * 60)
    print("БОТ ДЛЯ АНАЛИЗА РАСТЕНИЙ")
    print("=" * 60)
    print(f"Папка ввода: {os.path.abspath(INPUT_PATH)}")
    print(f"Папка вывода: {os.path.abspath(OUTPUT_PATH)}")
    print(f"Макс. размер файла: {MAX_FILE_SIZE_MB} МБ")
    print(f"Таймауты: 180 секунд")
    print("=" * 60)

    # Тест подключения
    try:
        print("Проверка подключения к Telegram API...")
        me = bot.get_me()
        print(f"УСПЕХ! Бот @{me.username} (ID: {me.id}) готов к работе")
        print("=" * 60)
    except Exception as e:
        print(f"Предупреждение: {e}")
        print("Бот все равно запускается...")
        print("=" * 60)

    # Запуск с обработкой ошибок
    while True:
        try:
            print("Запуск polling...")
            bot.infinity_polling(timeout=180, long_polling_timeout=180)
        except KeyboardInterrupt:
            print("\nБот остановлен пользователем")
            break
        except Exception as e:
            print(f"Ошибка: {e}")
            print("Перезапуск через 5 секунд...")
            time.sleep(5)
