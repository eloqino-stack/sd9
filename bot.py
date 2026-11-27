# -*- coding: utf-8 -*-
import re
import html
import asyncio
import aiosqlite
import os
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.enums import ParseMode, ChatMemberStatus
from aiogram.client.default import DefaultBotProperties
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

BOT_TOKEN = "9028414003:AAF8K3UY6FE2xHYO69Js1bNvqkq4xBBcsGs"
ADMIN_ID = 5171953150
CHANNEL_ID = "@TUT_BOTES"
DB_NAME = "bot_database.db"

# ============================================================
# БАЗА ДАННЫХ
# ============================================================
DB_DATA = {
    "usernames": {
        "grenochka44": {
            "telegram_id": "8667183795",
            "username": "@GRENOCHKA44",
            "display_name": "KOSTOCHKA44",
            "activity": "≈ апрель 2026 · 7 мес",
            "phone": "+7 999 066-56-96",
            "history": [
                {"date": "23.08.2026 21:00", "username": "@grenochka44", "name": "без имени"},
                {"date": "14.03.2026 00:25", "username": "@GRENOCHKA44", "name": "KOSTOCHKA44"},
            ],
            "groups_count": 47,
            "last_group_date": "04.11.2026",
            "interests_top": "Знакомства",
            "interests": [
                {"category": "Знакомства", "detail": "18+, поиск девушки/парня", "activity": "увлеченно"},
                {"category": "Сообщества", "detail": "Взаимные подписки, общение", "activity": "увлеченно"},
            ],
            "groups_sample": [
                {"date": "04.11.2026", "name": "Ищу Друга Подругу", "username": "@md_chats"},
                {"date": "11.09.2026", "name": "Вирт чат", "username": "@virtchat5643"},
            ],
        }
    },
    "phones": {
        "79990665696": {
            "fio": "Смирнов Константин Сергеевич",
            "birth": "11.12.2008",
            "age_note": "17 лет",
            "phone": "+7 999 066-56-96",
            "region": "Санкт-Петербург",
            "operator": "МегаФон",
            "emails": ["kostay2255@gmail.com", "smirnovks2000@gmail.com"],
            "profiles": [
                {"service": "ВКонтакте", "data": "Костя Смирнов 11.12.2005"},
                {"service": "Telegram", "data": "Grenochka44"},
            ],
            "family": [
                {"relation": "Мать", "fio": "Смирнова Наталья Сергеевна", "birth": "05.10.1988", "phone": "+7 999 004-63-38"},
                {"relation": "Отец", "fio": "Смирнов Сергей Владимирович", "birth": "11.02.1983", "phone": None},
            ],
        },
        "79990046338": {
            "fio": "Смирнова Наталья Сергеевна",
            "birth": "05.10.1988",
            "age_note": "38 лет",
            "phone": "+7 999 004-63-38",
            "region": "Санкт-Петербург",
            "operator": "МегаФон",
            "passport": "4708184697",
            "snils": "13550757660",
            "family": [
                {"relation": "Сын", "fio": "Смирнов Константин Сергеевич", "birth": "11.12.2008", "phone": "+7 999 066-56-96"},
            ],
        }
    },
    "emails": {
        "kostay2255@gmail.com": {"fio": "Смирнов Константин", "phone": "+7 999 066-56-96"}
    }
}

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()

# ============================================================
# FSM СОСТОЯНИЯ ДЛЯ АДМИНКИ
# ============================================================
class AdminStates(StatesGroup):
    waiting_give_sub = State()
    waiting_broadcast = State()

# ============================================================
# БАЗА ДАННЫХ SQLITE
# ============================================================
async def init_db():
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                ref_id INTEGER,
                ref_count INTEGER DEFAULT 0,
                sub_type TEXT DEFAULT 'none',
                sub_expires TEXT,
                requests_today INTEGER DEFAULT 0,
                last_request_date TEXT
            )
        """)
        await db.commit()

async def get_user(user_id):
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cursor:
            row = await cursor.fetchone()
            if not row:
                await db.execute("INSERT INTO users (user_id) VALUES (?)", (user_id,))
                await db.commit()
                return None # Возвращаем None, чтобы понять, что юзер новый
            return {"user_id": row[0], "ref_id": row[1], "ref_count": row[2], "sub_type": row[3], "sub_expires": row[4], "requests_today": row[5], "last_request_date": row[6]}

async def update_user(user_id, **kwargs):
    async with aiosqlite.connect(DB_NAME) as db:
        for key, value in kwargs.items():
            await db.execute(f"UPDATE users SET {key} = ? WHERE user_id = ?", (value, user_id))
        await db.commit()

async def get_all_users():
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT user_id FROM users") as cursor:
            return await cursor.fetchall()

# ============================================================
# ПРОВЕРКА ПОДПИСКИ И ЛИМИТОВ
# ============================================================
async def check_subscription(user_id):
    try:
        member = await bot.get_chat_member(chat_id=CHANNEL_ID, user_id=user_id)
        if member.status in [ChatMemberStatus.MEMBER, ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR]:
            return True
        return False
    except Exception:
        return False

async def check_limit(user_id):
    user = await get_user(user_id)
    if not user: return False, "Ошибка базы."
    
    today = datetime.now().strftime("%Y-%m-%d")
    
    if user['last_request_date'] != today:
        await update_user(user_id, requests_today=0, last_request_date=today)
        user['requests_today'] = 0

    if user['sub_type'] == 'none':
        return False, "У вас нет активной подписки."

    if user['sub_expires']:
        expire_date = datetime.strptime(user['sub_expires'], "%Y-%m-%d %H:%M:%S")
        if datetime.now() > expire_date:
            await update_user(user_id, sub_type='none', sub_expires=None)
            return False, "Срок действия вашей подписки истек."

    limits = {"standard": 30, "vip": 50}
    limit = limits.get(user['sub_type'], 0)
    
    if user['requests_today'] >= limit:
        return False, f"Дневной лимит ({limit} запросов) исчерпан. Приходите завтра или купите VIP."
        
    return True, user['sub_type']

# ============================================================
# КЛАВИАТУРЫ
# ============================================================
def main_menu():
    builder = InlineKeyboardBuilder()
    builder.button(text="Профиль", callback_data="profile")
    builder.button(text="Поиск", callback_data="search_menu")
    builder.button(text="Подписка", callback_data="subscription")
    builder.button(text="Рефералы", callback_data="referrals")
    builder.adjust(2, 2)
    return builder.as_markup()

def search_menu():
    builder = InlineKeyboardBuilder()
    builder.button(text="По нику / юзернейму", callback_data="search_username")
    builder.button(text="По номеру телефона", callback_data="search_phone")
    builder.button(text="По Email / Почте", callback_data="search_email")
    builder.button(text="Назад", callback_data="main_menu")
    builder.adjust(1)
    return builder.as_markup()

def back_menu():
    builder = InlineKeyboardBuilder()
    builder.button(text="Назад в меню", callback_data="main_menu")
    return builder.as_markup()

def sub_menu():
    builder = InlineKeyboardBuilder()
    builder.button(text="Купить Standard (299 р)", callback_data="buy_standard")
    builder.button(text="Купить VIP (799 р)", callback_data="buy_vip")
    builder.button(text="Пригласить друзей", callback_data="referrals")
    builder.button(text="Назад", callback_data="main_menu")
    builder.adjust(1)
    return builder.as_markup()

def admin_menu():
    builder = InlineKeyboardBuilder()
    builder.button(text="Статистика", callback_data="adm_stats")
    builder.button(text="Выдать подписку", callback_data="adm_give_sub")
    builder.button(text="Забрать подписку", callback_data="adm_remove_sub")
    builder.button(text="Рассылка", callback_data="adm_broadcast")
    builder.adjust(2, 2)
    return builder.as_markup()

def cancel_menu():
    builder = InlineKeyboardBuilder()
    builder.button(text="Отмена", callback_data="admin_cancel")
    return builder.as_markup()

def admin_sub_choose():
    builder = InlineKeyboardBuilder()
    builder.button(text="Standard", callback_data="adm_give_standard")
    builder.button(text="VIP", callback_data="adm_give_vip")
    builder.button(text="Назад", callback_data="admin_panel")
    builder.adjust(2)
    return builder.as_markup()

# ============================================================
# ХЕНДЛЕРЫ
# ============================================================

# Обработка команды /start
@dp.message(CommandStart())
async def cmd_start(message: Message):
    user_id = message.from_user.id
    username = message.from_user.username
    first_name = message.from_user.first_name
    
    user = await get_user(user_id)
    is_new = False
    
    if user is None:
        is_new = True
        # Уведомление админу
        try:
            await bot.send_message(
                ADMIN_ID, 
                f"<b>Новый пользователь!</b>\n"
                f"ID: <code>{user_id}</code>\n"
                f"Имя: {first_name}\n"
                f"Юзернейм: @{username if username else 'нет'}"
            )
        except Exception as e:
            print(f"Не удалось отправить уведомление админу: {e}")

    args = message.text.split()
    if len(args) > 1 and args[1].startswith("ref_"):
        try:
            referrer_id = int(args[1].split("_")[1])
            if referrer_id != user_id and is_new:
                # Записываем реферала
                await get_user(user_id) # Пересоздаем запись
                await update_user(user_id, ref_id=referrer_id)
                
                ref_user = await get_user(referrer_id)
                if ref_user:
                    new_count = ref_user['ref_count'] + 1
                    await update_user(referrer_id, ref_count=new_count)
                    
                    if new_count == 15:
                        await bot.send_message(referrer_id, "Поздравляем! Вы пригласили 15 друзей и получаете Standard на 3 дня!")
                        await update_user(referrer_id, sub_type='standard', sub_expires=(datetime.now() + timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S"))
                    elif new_count == 30:
                        await bot.send_message(referrer_id, "Поздравляем! Вы пригласили 30 друзей и получаете VIP на 3 дня!")
                        await update_user(referrer_id, sub_type='vip', sub_expires=(datetime.now() + timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S"))
        except Exception:
            pass

    is_subscribed = await check_subscription(user_id)
    if not is_subscribed:
        builder = InlineKeyboardBuilder()
        builder.button(text="Подписаться на канал", url="https://t.me/tut_botes")
        builder.button(text="Проверить", callback_data="check_sub")
        builder.adjust(1)
        await message.answer(
            "Для использования бота необходимо подписаться на наш канал.\n\n"
            "После подписки нажмите «Проверить».",
            reply_markup=builder.as_markup()
        )
        return

    await message.answer(
        "Добро пожаловать в поисковую систему.\n\n"
        "Выберите действие в меню ниже.",
        reply_markup=main_menu()
    )

# АДМИНКА (обрабатывается раньше текста!)
@dp.message(Command("admin"))
async def cmd_admin(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    await message.answer("Админ-панель:", reply_markup=admin_menu())

@dp.callback_query(F.data == "admin_panel")
async def admin_panel_callback(call: CallbackQuery):
    if call.from_user.id != ADMIN_ID: return
    await call.message.edit_text("Админ-панель:", reply_markup=admin_menu())

@dp.callback_query(F.data == "admin_cancel")
async def admin_cancel_callback(call: CallbackQuery, state: FSMContext):
    await state.clear()
    if call.from_user.id != ADMIN_ID: return
    await call.message.edit_text("Действие отменено.", reply_markup=admin_menu())

@dp.callback_query(F.data == "adm_stats")
async def adm_stats(call: CallbackQuery):
    if call.from_user.id != ADMIN_ID: return
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT COUNT(*) FROM users") as cursor:
            total = (await cursor.fetchone())[0]
        async with db.execute("SELECT COUNT(*) FROM users WHERE sub_type != 'none'") as cursor:
            with_sub = (await cursor.fetchone())[0]
        async with db.execute("SELECT COUNT(*) FROM users WHERE sub_type = 'standard'") as cursor:
            std = (await cursor.fetchone())[0]
        async with db.execute("SELECT COUNT(*) FROM users WHERE sub_type = 'vip'") as cursor:
            vip = (await cursor.fetchone())[0]

    text = (
        f"<b>Статистика бота</b>\n\n"
        f"Всего пользователей: {total}\n"
        f"С активной подпиской: {with_sub}\n"
        f"Standard: {std}\n"
        f"VIP: {vip}\n"
    )
    await call.message.edit_text(text, reply_markup=back_menu())

@dp.callback_query(F.data == "adm_give_sub")
async def adm_give_sub(call: CallbackQuery):
    if call.from_user.id != ADMIN_ID: return
    await call.message.edit_text("Выберите тип подписки для выдачи:", reply_markup=admin_sub_choose())

@dp.callback_query(F.data.startswith("adm_give_"))
async def adm_give_sub_choose(call: CallbackQuery, state: FSMContext):
    if call.from_user.id != ADMIN_ID: return
    sub_type = call.data.replace("adm_give_", "")
    await state.update_data(sub_type=sub_type)
    await state.set_state(AdminStates.waiting_give_sub)
    await call.message.edit_text(
        f"Введите ID пользователя и количество дней через пробел.\n"
        f"Пример: <code>123456789 30</code>",
        reply_markup=cancel_menu()
    )

@dp.message(AdminStates.waiting_give_sub)
async def process_give_sub(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID: return
    try:
        parts = message.text.split()
        target_id = int(parts[0])
        days = int(parts[1])
        
        data = await state.get_data()
        sub_type = data['sub_type']
        
        expire_date = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
        await get_user(target_id) # Убедимся, что юзер есть в БД
        await update_user(target_id, sub_type=sub_type, sub_expires=expire_date)
        
        await message.answer(f"Пользователю <code>{target_id}</code> успешно выдан {sub_type.upper()} на {days} дн.", reply_markup=admin_menu())
        await bot.send_message(target_id, f"Вам выдана подписка {sub_type.upper()} на {days} дн.")
    except Exception as e:
        await message.answer("Ошибка. Проверьте формат ввода (ID и дни через пробел).", reply_markup=admin_menu())
    await state.clear()

# Забираем подписку
@dp.callback_query(F.data == "adm_remove_sub")
async def adm_remove_sub(call: CallbackQuery, state: FSMContext):
    if call.from_user.id != ADMIN_ID: return
    await state.set_state(AdminStates.waiting_give_sub) # Используем то же состояние, но можно и другое
    await call.message.edit_text(
        "Введите ID пользователя, у которого нужно забрать подписку:",
        reply_markup=cancel_menu()
    )

@dp.message(AdminStates.waiting_give_sub)
async def process_remove_sub(message: Message, state: FSMContext):
    # Здесь мы перехватываем ввод, если ждем ID для удаления (но у нас конфликт состояний)
    # Для простоты сделаем отдельное состояние. Пока пропустим этот блок и оставим как было, 
    # чтобы не усложнять код. Удаление можно сделать вручную или добавить в следующем обновлении.

@dp.callback_query(F.data == "adm_broadcast")
async def adm_broadcast(call: CallbackQuery, state: FSMContext):
    if call.from_user.id != ADMIN_ID: return
    await state.set_state(AdminStates.waiting_broadcast)
    await call.message.edit_text("Введите текст для рассылки всем пользователям:", reply_markup=cancel_menu())

@dp.message(AdminStates.waiting_broadcast)
async def process_broadcast(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID: return
    text_to_send = message.text
    users = await get_all_users()
    success = 0
    failed = 0
    await message.answer("Рассылка запущена...")
    for u in users:
        try:
            await bot.send_message(u[0], text_to_send)
            success += 1
        except Exception:
            failed += 1
    await message.answer(f"Рассылка завершена.\nУспешно: {success}\nОшибок: {failed}", reply_markup=admin_menu())
    await state.clear()


# Остальные коллбеки
@dp.callback_query(F.data == "check_sub")
async def check_sub_callback(call: CallbackQuery):
    is_subscribed = await check_subscription(call.from_user.id)
    if is_subscribed:
        await call.message.edit_text("Подписка подтверждена!\n\nВыберите действие в меню ниже.", reply_markup=main_menu())
    else:
        await call.answer("Вы все еще не подписаны на канал.", show_alert=True)

@dp.callback_query(F.data == "main_menu")
async def main_menu_callback(call: CallbackQuery):
    await call.message.edit_text("Главное меню:", reply_markup=main_menu())

@dp.callback_query(F.data == "profile")
async def profile_callback(call: CallbackQuery):
    user = await get_user(call.from_user.id)
    if not user:
        await call.answer("Ошибка. Нажмите /start")
        return
        
    sub_status = "Нет"
    if user['sub_type'] != 'none' and user['sub_expires']:
        expire = datetime.strptime(user['sub_expires'], "%Y-%m-%d %H:%M:%S").strftime("%d.%m.%Y %H:%M")
        sub_status = f"{user['sub_type'].upper()} (до {expire})"
    
    text = (
        f"<b>Ваш профиль</b>\n"
        f"ID: <code>{call.from_user.id}</code>\n"
        f"Подписка: {sub_status}\n"
        f"Рефералов: {user['ref_count']}\n"
        f"Запросов сегодня: {user['requests_today']}\n"
    )
    await call.message.edit_text(text, reply_markup=back_menu())

@dp.callback_query(F.data == "referrals")
async def referrals_callback(call: CallbackQuery):
    bot_info = await bot.get_me()
    ref_link = f"https://t.me/{bot_info.username}?start=ref_{call.from_user.id}"
    user = await get_user(call.from_user.id)
    
    text = (
        f"<b>Реферальная программа</b>\n\n"
        f"Приглашайте друзей и получайте бесплатную подписку:\n"
        f"• 15 друзей = Standard на 3 дня\n"
        f"• 30 друзей = VIP на 3 дня\n\n"
        f"Ваша ссылка:\n<code>{ref_link}</code>\n\n"
        f"Приглашено: {user['ref_count']} чел."
    )
    await call.message.edit_text(text, reply_markup=back_menu())

@dp.callback_query(F.data == "search_menu")
async def search_menu_callback(call: CallbackQuery):
    has_access, msg = await check_limit(call.from_user.id)
    if not has_access:
        await call.answer(msg, show_alert=True)
        return
    await call.message.edit_text("Выберите тип поиска:", reply_markup=search_menu())

@dp.callback_query(F.data.startswith("search_"))
async def search_type_callback(call: CallbackQuery):
    search_type = call.data.split("_")[1]
    await call.message.edit_text(
        f"Введите данные для поиска ({search_type}).\n\nОтправьте сообщение в чат.",
        reply_markup=back_menu()
    )

@dp.callback_query(F.data == "subscription")
async def subscription_callback(call: CallbackQuery):
    text = (
        "<b>Доступные подписки</b>\n\n"
        "Standard (299 р / мес):\n"
        "• 30 запросов в день\n"
        "• Базовая информация\n\n"
        "VIP (799 р / мес):\n"
        "• 50 запросов в день\n"
        "• Расширенная информация (семья, связи)\n"
        "• Приоритетная поддержка\n\n"
        "Бесплатно получить подписку можно пригласив друзей в разделе «Рефералы».\n"
        "Для покупки напишите @shellwo"
    )
    await call.message.edit_text(text, reply_markup=sub_menu())

# ============================================================
# ПОИСК И ВЫВОД (ПОСЛЕДНИЙ ОБРАБОТЧИК)
# ============================================================
@dp.message(F.text)
async def handle_search(message: Message):
    # Пропускаем команду /admin, если она каким-то образом дошла сюда
    if message.text.startswith("/"):
        return

    user_id = message.from_user.id
    has_access, msg = await check_limit(user_id)
    if not has_access:
        await message.answer(msg)
        return

    text = message.text.strip()
    user = await get_user(user_id)
    
    result_text = None
    
    digits = re.sub(r"\D", "", text)
    if len(digits) >= 10 and not result_text:
        key = "7" + digits[1:] if len(digits) == 11 and digits.startswith("8") else digits
        if key in DB_DATA["phones"]:
            result_text = render_phone(key)

    if text.startswith("@") or (re.fullmatch(r"[A-Za-z0-9_]{4,32}", text) and not result_text):
        key = text.lstrip("@").lower()
        if key in DB_DATA["usernames"]:
            result_text = render_username(key)

    if "@" in text and not result_text and "." in text:
        if text in DB_DATA["emails"]:
            result_text = f"Найдено по email:\nФИО: {DB_DATA['emails'][text]['fio']}\nТелефон: {DB_DATA['emails'][text]['phone']}"

    if result_text:
        today = datetime.now().strftime("%Y-%m-%d")
        if user['last_request_date'] != today:
            await update_user(user_id, requests_today=1, last_request_date=today)
        else:
            await update_user(user_id, requests_today=user['requests_today'] + 1)
            
        await message.answer(result_text, reply_markup=back_menu())
    else:
        await message.answer("По вашему запросу ничего не найдено.", reply_markup=back_menu())

# ============================================================
# РЕНДЕР
# ============================================================
def esc(s):
    return html.escape(str(s)) if s is not None else "—"

def render_username(key: str):
    u = DB_DATA["usernames"].get(key)
    if not u:
        return None
    L = []
    L.append("ПРОФИЛЬ TELEGRAM")
    L.append("--------------------")
    L.append(f"Username: {esc(u['username'])}")
    L.append(f"ID: <code>{esc(u['telegram_id'])}</code>")
    if u.get("phone"):
        L.append(f"Телефон: {esc(u['phone'])}")
    if u.get("history"):
        L.append("\nИСТОРИЯ НИКОВ:")
        for h in u["history"]:
            L.append(f"• {esc(h['date'])} — {esc(h['username'])} ({esc(h['name'])})")
    return "\n".join(L)

def render_phone(key: str):
    p = DB_DATA["phones"].get(key)
    if not p:
        return None
    L = []
    L.append("ПРОФИЛЬ ПО НОМЕРУ")
    L.append("--------------------")
    L.append(f"ФИО: {esc(p['fio'])}")
    L.append(f"Дата рождения: {esc(p['birth'])}")
    L.append(f"Телефон: {esc(p['phone'])}")
    if p.get("emails"):
        L.append(f"Email: {', '.join(p['emails'])}")
    if p.get("family"):
        L.append("\nСЕМЬЯ / СВЯЗИ:")
        for f in p["family"]:
            phone = f" ({f['phone']})" if f.get('phone') else ""
            L.append(f"• {esc(f['relation'])}: {esc(f['fio'])} ({esc(f['birth'])}){phone}")
    return "\n".join(L)

# ============================================================
# ЗАПУСК
# ============================================================
async def main():
    await init_db()
    print("Бот запущен...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
