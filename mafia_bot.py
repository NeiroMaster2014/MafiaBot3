import asyncio
import logging
import random
import uuid
import time
import os
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import CommandStart, CommandObject, Command
from aiogram.utils.keyboard import ReplyKeyboardBuilder, InlineKeyboardBuilder
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove, InlineKeyboardButton, CallbackQuery
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

# --- НАСТРОЙКИ ---
TOKEN = "BOT_TOKEN"
ADMIN_ID = ADMIN_ID # <--- ЗАМЕНИ ЭТО НА СВОЙ ЦИФРОВОЙ ID

# Включаем HTML для жирного текста
bot = Bot(token=TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()
logging.basicConfig(level=logging.INFO)

# --- КОНСТАНТЫ ---
EMOJIS = list("😀😃😄😁😆😅😂🤣🥲☺️😊😇🙂🙃😉😌😍🥰😘😗😙😚😋😛😝😜🤪🤨🧐🤓😎🥸🤩🥳😏😒😞😔😟😕🙁☹️😣😖😫😩🥺😢😭😤😠😡🤬🤯😳🥵🥶😱😨😰😥😓🤗🤔🤭🤫🤥😶😐😑😬🙄😯😦😧😮😲🥱😴🤤😪😵🤐🥴🤢🤮🤧😷🤒🤕🤑🤠😈👿👹👺🤡💩👻💀☠️👽👾🤖🎃")

ROLE_DESC = {
    "mafia": "👿 <b>Мафия</b>: Убивает ночью. Знает предателя.",
    "citizen": "🧑‍🌾 <b>Мирный</b>: Ищет мафию днем. Ночью спит.",
    "sheriff": "🤠 <b>Шериф</b>: Стреляет ночью. Попал в мафию — победа.",
    "beauty": "💃 <b>Красотка</b>: Блокирует игрока на ночь и день.",
    "trickster": "🕵️ <b>Хитрец</b>: Узнает точную роль игрока.",
    "traitor": "👺 <b>Предатель</b>: Играет за мафию, но видится как мирный."
}

RANKS = {
    0: "Игрок",
    1000: "Любитель",
    2000: "Профи",
    4500: "Чемпион",
    10000: "Мафиози"
}

# --- ХРАНИЛИЩЕ ДАННЫХ ---
games = {} 
temp_creation = {} 
users_db = {}
case_sessions = {}

# --- ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ (ЭКОНОМИКА) ---
def get_user(uid):
    if uid not in users_db:
        users_db[uid] = {
            "coins": 0,
            "tokens": 0,
            "xp": 0,
            "case_time": 0.0,
            # inventory: 'anon' (bool - куплено ли), 'eye' (int - кол-во), 'choice' (int - кол-во)
            "inventory": {"anon": False, "eye": 0, "choice": 0},
            # settings: 'anon_active' (bool - включена ли анонимность)
            "settings": {"anon_active": False}
        }
    return users_db[uid]

def get_rank_name(xp):
    current_rank = "Игрок"
    for threshold, name in sorted(RANKS.items()):
        if xp >= threshold:
            current_rank = name
        else:
            break
    return current_rank

def format_time(seconds):
    m, s = divmod(seconds, 60)
    h, m = divmod(m, 60)
    return f"{int(h)}ч {int(m)}м"

# --- КЛАВИАТУРЫ ---
def kb_main():
    b = ReplyKeyboardBuilder()
    b.button(text="🎮 Создать игру")
    b.button(text="🔍 Найти игру")
    b.button(text="🛒 Магазин")
    b.button(text="🎒 Инвентарь")
    b.button(text="👤 Профиль")
    b.button(text="🎁 Бесплатный кейс")
    b.button(text="📚 Роли")
    b.adjust(2, 2, 2, 1)
    return b.as_markup(resize_keyboard=True)

def kb_shop():
    b = InlineKeyboardBuilder()
    b.button(text="👻 Анонимность - 500 💰", callback_data="buy_anon")
    b.button(text="👁 Всевидящее Око - 500 💰", callback_data="buy_eye")
    b.button(text="🃏 Право выбора - 650 💰", callback_data="buy_choice")
    b.adjust(1)
    return b.as_markup()

def kb_inventory(uid):
    u = get_user(uid)
    b = InlineKeyboardBuilder()
    
    # Анонимность
    if u['inventory']['anon']:
        status = "✅ Вкл" if u['settings']['anon_active'] else "🔴 Выкл"
        b.button(text=f"👻 Анонимность: {status}", callback_data="toggle_anon")
    
    # Око
    if u['inventory']['eye'] > 0:
        b.button(text=f"👁 Око ({u['inventory']['eye']} шт.) - Использовать", callback_data="use_eye")
        
    # Право выбора
    if u['inventory']['choice'] > 0:
        b.button(text=f"🃏 Право выбора ({u['inventory']['choice']} шт.) - Использовать", callback_data="use_choice")
        
    b.adjust(1)
    return b.as_markup()

def kb_role_choice():
    b = InlineKeyboardBuilder()
    for role in ROLE_DESC.keys():
        b.button(text=role.capitalize(), callback_data=f"setrole_{role}")
    b.adjust(2)
    return b.as_markup()

def kb_create_type():
    b = ReplyKeyboardBuilder()
    b.button(text="🔓 Открытая")
    b.button(text="🔒 Приватная")
    b.button(text="🔙 Главное меню")
    b.adjust(2)
    return b.as_markup(resize_keyboard=True)

def kb_create_anon():
    b = ReplyKeyboardBuilder()
    b.button(text="🎭 Анонимная")
    b.button(text="👀 Видны ники")
    b.button(text="🔙 Главное меню")
    b.adjust(2)
    return b.as_markup(resize_keyboard=True)

def kb_lobby(is_creator):
    b = ReplyKeyboardBuilder()
    if is_creator: b.button(text="🚀 Начать игру")
    b.button(text="🎒 Инвентарь") # Добавил в лобби
    b.button(text="❌ Покинуть игру")
    b.adjust(1, 2)
    return b.as_markup(resize_keyboard=True)

def kb_game_day():
    b = ReplyKeyboardBuilder()
    b.button(text="🗳 Голосовать")
    b.button(text="❌ Покинуть игру")
    b.adjust(2)
    return b.as_markup(resize_keyboard=True)

def kb_vote_list(game, self_id):
    b = ReplyKeyboardBuilder()
    for pid, p in game['players'].items():
        if p['alive'] and pid != self_id:
            b.button(text=f"⚖️ {get_name(game, pid)}")
    b.button(text="🔙 Отмена")
    b.adjust(2)
    return b.as_markup(resize_keyboard=True)

def kb_replay():
    b = ReplyKeyboardBuilder()
    b.button(text="✅ Играть ещё раз")
    b.button(text="⛔ В меню")
    b.adjust(2)
    return b.as_markup(resize_keyboard=True)

def kb_case_numbers():
    b = ReplyKeyboardBuilder()
    for i in range(1, 7):
        b.button(text=f"🎲 {i}")
    b.button(text="🔙 Главное меню")
    b.adjust(3)
    return b.as_markup(resize_keyboard=True)

# --- ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ (ИГРА) ---
def get_game(user_id):
    for gid, g in games.items():
        if user_id in g['players']: return gid, g
    return None, None

def get_name(game, uid):
    p = game['players'][uid]
    name = p['anon_name'] if game['settings']['anon'] else p['real_name']
    return name.replace("<", "&lt;").replace(">", "&gt;")

async def broadcast(gid, text, exclude=None):
    if gid not in games: return
    for pid in games[gid]['players']:
        if pid != exclude:
            try: await bot.send_message(pid, text)
            except: pass

# ==========================================
# ОБРАБОТЧИКИ (HANDLERS)
# ==========================================

@dp.message(CommandStart())
async def start(message: types.Message, command: CommandObject):
    get_user(message.from_user.id) 
    
    uid = message.from_user.id
    gid, game = get_game(uid)
    if game and game['status'] != 'lobby':
        await message.answer("⛔ <b>Вы находитесь в игре!</b>\nКоманда /start недоступна.", reply_markup=kb_game_day())
        return

    if command.args: await join_logic(message, command.args); return
    await message.answer("Привет! Это бот MafiaPlay! Играй в мафию с друзьями)", reply_markup=kb_main())

@dp.message(F.text == "🔙 Главное меню")
async def back(message: types.Message):
    uid = message.from_user.id
    if uid in temp_creation: del temp_creation[uid]
    if uid in case_sessions: del case_sessions[uid]
    await message.answer("Меню", reply_markup=kb_main())

@dp.message(F.text == "📚 Роли")
async def roles(message: types.Message):
    t = "\n\n".join([v for k,v in ROLE_DESC.items()])
    await message.answer(t, reply_markup=kb_main())

# --- АДМИН КОМАНДЫ ---
@dp.message(Command("givetoken"))
async def admin_givetoken(message: types.Message, command: CommandObject):
    if message.from_user.id != ADMIN_ID: return
    args = command.args.split() if command.args else []
    if len(args) != 2:
        await message.answer("Использование: /givetoken [кол-во] [id]")
        return
    try:
        amount = int(args[0])
        target_id = int(args[1])
        u = get_user(target_id)
        u['tokens'] += amount
        await message.answer(f"✅ Выдано {amount} токенов игроку {target_id}")
        await bot.send_message(target_id, f"💎 Вам начислено {amount} токенов администратором!")
    except:
        await message.answer("Ошибка. Проверь ID и число.")

@dp.message(Command("givecoins"))
async def admin_givecoins(message: types.Message, command: CommandObject):
    if message.from_user.id != ADMIN_ID: return
    args = command.args.split() if command.args else []
    if len(args) != 2:
        await message.answer("Использование: /givecoins [кол-во] [id]")
        return
    try:
        amount = int(args[0])
        target_id = int(args[1])
        u = get_user(target_id)
        u['coins'] += amount
        await message.answer(f"✅ Выдано {amount} монет игроку {target_id}")
        await bot.send_message(target_id, f"💰 Вам начислено {amount} монет администратором!")
    except:
        await message.answer("Ошибка.")

# --- МАГАЗИН И ИНВЕНТАРЬ ---
@dp.message(F.text == "🛒 Магазин")
async def shop_menu(message: types.Message):
    u = get_user(message.from_user.id)
    await message.answer(f"💰 Ваш баланс: {u['coins']} монет\n💎 Токены: {u['tokens']}\n\nВыберите товар:", reply_markup=kb_shop())

@dp.callback_query(F.data.startswith("buy_"))
async def buy_item(callback: CallbackQuery):
    uid = callback.from_user.id
    u = get_user(uid)
    item = callback.data.split("_")[1]
    
    price = 500
    if item == "choice": price = 650
    
    if u['coins'] < price:
        await callback.answer("❌ Недостаточно монет!", show_alert=True)
        return
    
    if item == "anon":
        if u['inventory']['anon']:
            await callback.answer("У вас уже куплена эта функция!", show_alert=True)
            return
        u['inventory']['anon'] = True
    elif item == "eye":
        u['inventory']['eye'] += 1
    elif item == "choice":
        u['inventory']['choice'] += 1
        
    u['coins'] -= price
    await callback.answer("✅ Успешная покупка!")
    await callback.message.edit_text(f"💰 Ваш баланс: {u['coins']} монет\nСпасибо за покупку!", reply_markup=kb_shop())

@dp.message(F.text == "🎒 Инвентарь")
@dp.message(Command("inventory"))
async def inventory_menu(message: types.Message):
    await message.answer("🎒 Ваш инвентарь:", reply_markup=kb_inventory(message.from_user.id))

@dp.callback_query(F.data == "toggle_anon")
async def toggle_anon(callback: CallbackQuery):
    u = get_user(callback.from_user.id)
    u['settings']['anon_active'] = not u['settings']['anon_active']
    status = "ВКЛЮЧЕНА" if u['settings']['anon_active'] else "ВЫКЛЮЧЕНА"
    await callback.answer(f"Анонимность {status}")
    await callback.message.edit_reply_markup(reply_markup=kb_inventory(callback.from_user.id))

@dp.callback_query(F.data == "use_choice")
async def use_choice(callback: CallbackQuery):
    uid = callback.from_user.id
    gid, game = get_game(uid)
    
    # Можно использовать только в лобби
    if not game or game['status'] != 'lobby':
        await callback.answer("❌ Использовать можно только в Лобби перед игрой!", show_alert=True)
        return
        
    await callback.message.edit_text("Выберите желаемую роль:", reply_markup=kb_role_choice())

@dp.callback_query(F.data.startswith("setrole_"))
async def set_role_choice(callback: CallbackQuery):
    uid = callback.from_user.id
    role = callback.data.split("_")[1]
    gid, game = get_game(uid)
    u = get_user(uid)
    
    if not game or game['status'] != 'lobby':
        await callback.answer("Ошибка. Вы не в лобби.", show_alert=True)
        return
        
    if u['inventory']['choice'] <= 0:
        await callback.answer("Предметы закончились.", show_alert=True)
        return

    # Сохраняем выбор в структуру игры
    if 'pre_chosen_roles' not in game: game['pre_chosen_roles'] = {}
    game['pre_chosen_roles'][uid] = role
    
    u['inventory']['choice'] -= 1
    
    await callback.answer(f"Роль {role} выбрана!")
    await callback.message.edit_text(f"✅ Вы использовали 'Право выбора'.\nВаша роль будет: <b>{role}</b> (если она есть в игре).")

@dp.callback_query(F.data == "use_eye")
async def use_eye(callback: CallbackQuery):
    uid = callback.from_user.id
    gid, game = get_game(uid)
    u = get_user(uid)
    
    # Только в игре
    if not game or game['status'] == 'lobby':
        await callback.answer("❌ Использовать можно только во время игры!", show_alert=True)
        return
    
    if u['inventory']['eye'] <= 0: return
    
    u['inventory']['eye'] -= 1
    
    # Формируем список ролей
    txt = "👁 <b>ВСЕВИДЯЩЕЕ ОКО:</b>\n\n"
    for pid, p in game['players'].items():
        r = p['role'] if p['role'] else "Нет"
        txt += f"👤 {p['real_name']} — {r}\n"
        
    await bot.send_message(uid, txt)
    await callback.answer("Предмет использован. Проверьте ЛС.")
    await callback.message.delete()


# --- ПРОФИЛЬ ---
@dp.message(F.text == "👤 Профиль")
async def profile_handler(message: types.Message):
    u = get_user(message.from_user.id)
    rank = get_rank_name(u['xp'])
    
    txt = (
        f"👤 <b>Профиль игрока:</b> {message.from_user.first_name}\n\n"
        f"🏅 <b>Звание:</b> {rank}\n"
        f"✨ <b>Опыт:</b> {u['xp']} XP\n"
        f"💰 <b>Монеты:</b> {u['coins']}\n"
        f"💎 <b>Токены:</b> {u['tokens']}"
    )
    await message.answer(txt, reply_markup=kb_main())

# --- БЕСПЛАТНЫЙ КЕЙС ---
@dp.message(F.text == "🎁 Бесплатный кейс")
async def free_case_menu(message: types.Message):
    uid = message.from_user.id
    u = get_user(uid)
    
    if time.time() < u['case_time']:
        left = u['case_time'] - time.time()
        await message.answer(f"⏳ Кейс перезаряжается!\nПриходите через: {format_time(left)}", reply_markup=kb_main())
        return
        
    await message.answer("🎁 <b>Бесплатный кейс!</b>\nУгадай число, которое выпадет на кубике (от 1 до 6).\nНаграда: <b>1 Токен 💎</b>.\nВыберите число:", reply_markup=kb_case_numbers())

@dp.message(F.text.startswith("🎲 "))
async def case_roll(message: types.Message):
    uid = message.from_user.id
    u = get_user(uid)
    if time.time() < u['case_time']:
        await message.answer("⛔ Вы уже открывали кейс.", reply_markup=kb_main())
        return
    try:
        guess = int(message.text.split(" ")[1])
        if not (1 <= guess <= 6): raise ValueError
    except: return

    sent_dice = await message.answer_dice(emoji="🎲")
    u['case_time'] = time.time() + (6 * 3600) 
    await asyncio.sleep(3)
    result = sent_dice.dice.value
    
    if result == guess:
        u['tokens'] += 1
        await message.answer(f"🎉 <b>ПОБЕДА!</b>\nВыпало число {result}.\nВы получили <b>1 Токен 💎</b>!", reply_markup=kb_main())
    else:
        await message.answer(f"😔 <b>Неудача...</b>\nВыпало число {result}, а вы ставили на {guess}.\nПопробуйте через 6 часов.", reply_markup=kb_main())


# --- КОМАНДА /LIST И КИК ---
@dp.message(Command("list"))
async def cmd_list(message: types.Message):
    uid = message.from_user.id
    gid, game = get_game(uid)
    if not game: await message.answer("Вы не в игре."); return
    if game['status'] != 'lobby': await message.answer("Список можно открыть только в лобби."); return
    if game['creator'] != uid: await message.answer("Команда доступна только создателю комнаты."); return
    builder = InlineKeyboardBuilder()
    text = "👥 <b>Список игроков:</b>\n\n"
    for pid, p in game['players'].items():
        name = p['real_name']
        role_marker = " (Создатель)" if pid == game['creator'] else ""
        text += f"👤 {name}{role_marker}\n"
        if pid != uid: builder.button(text=f"❌ Кикнуть {name}", callback_data=f"kick_{pid}")
    builder.adjust(1)
    await message.answer(text, reply_markup=builder.as_markup())

@dp.callback_query(F.data.startswith("kick_"))
async def kick_handler(callback: CallbackQuery):
    target_id = int(callback.data.split("_")[1])
    creator_id = callback.from_user.id
    gid, game = get_game(creator_id)
    if not game or game['creator'] != creator_id: await callback.answer("Ошибка доступа.", show_alert=True); return
    if target_id not in game['players']: await callback.answer("Игрок уже вышел.", show_alert=True); await callback.message.delete(); return
    kicked_name = game['players'][target_id]['real_name']
    del game['players'][target_id]
    await callback.answer(f"Игрок {kicked_name} удален.")
    await bot.send_message(target_id, "🚫 Вас исключили из комнаты.", reply_markup=kb_main())
    await broadcast(gid, f"🚫 <b>{kicked_name}</b> был исключен создателем.")
    await callback.message.delete()

# --- ВЫХОД ---
@dp.message(F.text.in_({"❌ Покинуть игру", "⛔ В меню"}))
async def leave(m: types.Message):
    uid = m.from_user.id
    gid, g = get_game(uid)
    if uid in temp_creation: del temp_creation[uid]
    if g:
        del g['players'][uid]
        await m.answer("Вы покинули игру.", reply_markup=kb_main())
        if g.get('minigame') and g['minigame']['type'] == 'words':
             if uid in g['minigame']['state']['order']: g['minigame']['state']['order'].remove(uid)
        if not g['players'] or (g['status'] == 'lobby' and uid == g['creator']):
            if gid in games: del games[gid]
            if g['players']: 
                 await broadcast(gid, "🚫 Создатель вышел, комната распущена.")
                 for pid in g['players']: await bot.send_message(pid, "Игра окончена.", reply_markup=kb_main())
        else:
            if g['status'] == 'lobby':
                 await bot.send_message(g['creator'], f"➖ <b>{m.from_user.first_name}</b> вышел. ({len(g['players'])})", reply_markup=kb_lobby(True))
                 for pid in g['players']:
                     if pid != g['creator']: await bot.send_message(pid, f"➖ {m.from_user.first_name} вышел.")
            else:
                await broadcast(gid, f"➖ {m.from_user.first_name} вышел.")
    else:
        await m.answer("Вы вышли в главное меню.", reply_markup=kb_main())

# --- СОЗДАНИЕ ИГРЫ ---
@dp.message(F.text == "🎮 Создать игру")
async def create_step1(message: types.Message):
    uid = message.from_user.id
    if get_game(uid)[0]: await message.answer("Вы уже в игре! Нажмите 'Покинуть игру'.", reply_markup=kb_main()); return
    await message.answer("Выберите тип комнаты:", reply_markup=kb_create_type())

@dp.message(F.text.in_({"🔓 Открытая", "🔒 Приватная"}))
async def create_step2(message: types.Message):
    uid = message.from_user.id
    temp_creation[uid] = {"type": "public" if "Открытая" in message.text else "private"}
    await message.answer("Настройка имен:", reply_markup=kb_create_anon())

@dp.message(F.text.in_({"🎭 Анонимная", "👀 Видны ники"}))
async def create_finish(message: types.Message):
    uid = message.from_user.id
    if uid not in temp_creation: await message.answer("Ошибка. Начните заново.", reply_markup=kb_main()); return
    settings = temp_creation.pop(uid)
    is_anon = True if "Анонимная" in message.text else False
    gid = str(uuid.uuid4())[:5].upper()
    games[gid] = {
        "status": "lobby", "creator": uid, "settings": {"anon": is_anon}, "type": settings['type'],
        "players": {uid: {"real_name": message.from_user.first_name, "anon_name": "Создатель", "role": None, "alive": True, "blocked": False}},
        "night_actions": {}, "votes": {}, "muted": [], "minigame": None, "processing_night": False, "night_timer_task": None,
        "pre_chosen_roles": {} # Для права выбора
    }
    txt = f"✅ Лобби <code>{gid}</code> создано!\n"
    if settings['type'] == 'private':
        me = await bot.get_me()
        txt += f"🔗 Ссылка: https://t.me/{me.username}?start={gid}\n"
    txt += "Используй /list чтобы управлять игроками."
    await message.answer(txt + "\nЖдем игроков...", reply_markup=kb_lobby(True))

# --- ПОИСК И ВХОД ---
@dp.message(F.text == "🔍 Найти игру")
async def find(message: types.Message):
    b = ReplyKeyboardBuilder()
    found = False
    for gid, g in games.items():
        if g['status'] == 'lobby' and g.get('type') == 'public':
            b.button(text=f"Вход {gid}")
            found = True
    b.button(text="🔙 Главное меню")
    b.adjust(2)
    await message.answer("Открытые комнаты:" if found else "Нет открытых игр.", reply_markup=b.as_markup(resize_keyboard=True))

@dp.message(F.text.startswith("Вход "))
async def join_btn(message: types.Message):
    await join_logic(message, message.text.split()[1])

async def join_logic(message, gid):
    game = games.get(gid)
    if not game or game['status'] != 'lobby': await message.answer("Ошибка входа.", reply_markup=kb_main()); return
    uid = message.from_user.id
    if uid in game['players']: await message.answer("Вы уже тут.", reply_markup=kb_lobby(False)); return
    
    game['players'][uid] = {"real_name": message.from_user.first_name, "anon_name": "Игрок", "role": None, "alive": True, "blocked": False}
    await message.answer("Вы в игре!", reply_markup=kb_lobby(False))
    
    # ПРОВЕРКА АНОНИМНОСТИ В ИНВЕНТАРЕ
    u = get_user(uid)
    join_name = message.from_user.first_name
    if u['inventory']['anon'] and u['settings']['anon_active']:
        join_name = "Аноним"
    
    creator_id = game['creator']
    await bot.send_message(creator_id, f"➕ <b>{join_name}</b> присоединился! Всего: {len(game['players'])}", reply_markup=kb_lobby(True))
    for pid in game['players']:
        if pid != uid and pid != creator_id: await bot.send_message(pid, f"➕ {join_name} зашел.")

# --- СТАРТ ИГРЫ ---
@dp.message(F.text == "🚀 Начать игру")
async def start_game(message: types.Message):
    uid = message.from_user.id
    gid, game = get_game(uid)
    if not game: await message.answer("Ошибка: игра не найдена."); return
    if game['creator'] != uid: await message.answer("⛔ Только создатель комнаты может начать игру!"); return
    
    pids = list(game['players'].keys())
    if len(pids) < 4: await message.answer("⚠️ Нужно минимум 4 игрока для начала игры!"); return
    
    # --- ЛОГИКА "ПРАВО ВЫБОРА" ---
    roles_pool = ['mafia'] + ['sheriff', 'beauty', 'trickster', 'traitor'][:len(pids)-2]
    while len(roles_pool) < len(pids): roles_pool.append('citizen')
    
    # Назначаем роли тем, кто использовал предмет
    pre_chosen = game.get('pre_chosen_roles', {})
    
    # Сначала назначаем выбранные, если они есть в пуле
    for pid in pids:
        if pid in pre_chosen:
            wanted = pre_chosen[pid]
            # Ищем роль в пуле (учитывая citizen)
            if wanted in roles_pool:
                roles_pool.remove(wanted)
                game['players'][pid]['role'] = wanted
            elif wanted == 'citizen' and 'citizen' in roles_pool:
                 roles_pool.remove('citizen')
                 game['players'][pid]['role'] = 'citizen'
            else:
                # Если роль уже занята, игрок получит рандом (предмет сгорает впустую, но это честно)
                pass
                
    random.shuffle(roles_pool)
    
    # Раздаем остальным
    for pid in pids:
        if game['players'][pid]['role'] is None:
            game['players'][pid]['role'] = roles_pool.pop(0)
            
    # Присваиваем имена
    game['status'] = 'day'
    mafia_name = "???"
    for i, pid in enumerate(pids):
        game['players'][pid]['anon_name'] = f"Аноним {i+1}"
        if game['players'][pid]['role'] == 'mafia': mafia_name = get_name(game, pid)
        
    for pid in pids:
        r = game['players'][pid]['role']
        info = ROLE_DESC.get(r, r)
        if r == 'traitor': info += f"\n(Мафия — <b>{mafia_name}</b>)"
        try: await bot.send_message(pid, f"🎭 <b>РОЛИ РАЗДАНЫ</b>\nВаше имя: <b>{get_name(game, pid)}</b>\n{info}\n\n☀️ День 1. Минута на общение.", reply_markup=kb_game_day())
        except Exception as e: logging.error(f"Error: {e}")
        
    asyncio.create_task(day_cycle(gid))

# --- ДЕНЬ ---
async def day_cycle(gid):
    await asyncio.sleep(60)
    game = games.get(gid)
    if not game or game['status'] != 'day': return
    
    counts = {}
    for t in game['votes'].values(): counts[t] = counts.get(t, 0) + 1
    msg = "🗳 <b>ИТОГИ ГОЛОСОВАНИЯ</b>\n"
    if counts:
        top = sorted(counts.items(), key=lambda x: x[1], reverse=True)
        victim, c = top[0]
        if len(top) > 1 and top[1][1] == c: msg += "Ничья. Никто не повешен."
        else:
            msg += f"Повешен: <b>{get_name(game, victim)}</b>.\n"
            game['players'][victim]['alive'] = False
            r_ru = ROLE_DESC.get(game['players'][victim]['role'], "Роль").split(":")[0]
            msg += f"Был: {r_ru}"
    else: msg += "Голосов не было."
    
    game['votes'] = {}
    await broadcast(gid, msg)
    if await check_win(gid): return
    await start_night(gid)

@dp.message(F.text == "🗳 Голосовать")
async def vote_ui(m: types.Message):
    uid = m.from_user.id
    gid, g = get_game(uid)
    if g and g['status'] == 'day':
        if not g['players'][uid]['alive']: await m.answer("Мертвые не голосуют."); return
        if g['players'][uid]['blocked']: await m.answer("Вы заблокированы красоткой!"); return
        await m.answer("Кто?", reply_markup=kb_vote_list(g, uid))

@dp.message(F.text.startswith("⚖️ "))
async def vote_do(m: types.Message):
    uid = m.from_user.id
    gid, g = get_game(uid)
    if not g or g['status'] != 'day': return
    tn = m.text.split(" ", 1)[1]
    tid = None
    for pid, p in g['players'].items():
        if get_name(g, pid) == tn: tid = pid
    if tid:
        g['votes'][uid] = tid
        await m.answer("Принято.", reply_markup=kb_game_day())
    else: await m.answer("Игрок не найден.")

# --- НОЧЬ ---
async def start_night(gid):
    game = games[gid]
    game['status'] = 'night'
    game['night_actions'] = {}
    game['processing_night'] = False
    await broadcast(gid, "🌃 <b>НОЧЬ</b>. Город засыпает... (1 минута)")
    
    active_roles = ['mafia', 'sheriff', 'beauty', 'trickster']
    targets = [(pid, get_name(game, pid)) for pid, p in game['players'].items() if p['alive']]
    has_active = False
    for pid, p in game['players'].items():
        if p['alive'] and p['role'] in active_roles:
            has_active = True
            b = ReplyKeyboardBuilder()
            for tid, tname in targets:
                if tid != pid:
                    icon = "🔪" if p['role']=='mafia' else "🔫" if p['role']=='sheriff' else "💋" if p['role']=='beauty' else "🔍"
                    b.button(text=f"{icon} {tname}")
            b.adjust(2)
            await bot.send_message(pid, "Ваш ход:", reply_markup=b.as_markup(resize_keyboard=True))
        elif p['alive']: await bot.send_message(pid, "Спите...", reply_markup=ReplyKeyboardRemove())
            
    game['night_timer_task'] = asyncio.create_task(night_timer_func(gid))
    if not has_active: await asyncio.sleep(5); await end_night(gid)

async def night_timer_func(gid):
    try: await asyncio.sleep(60); await end_night(gid)
    except asyncio.CancelledError: pass

@dp.message(F.text.startswith(("🔪", "🔫", "💋", "🔍")))
async def night_handler(message: types.Message):
    uid = message.from_user.id
    gid, game = get_game(uid)
    if not game or game['status'] != 'night': return
    if uid in game['night_actions']: await message.answer("⛔ <b>Вы уже сделали ход этой ночью!</b>\nЖдите утра."); return
    
    target_name = message.text.split(" ", 1)[1]
    target_id = None
    for pid, p in game['players'].items():
        if get_name(game, pid) == target_name: target_id = pid
    if target_id:
        my_role = game['players'][uid]['role']
        if my_role == 'trickster':
            r_ru = ROLE_DESC.get(game['players'][target_id]['role'], "Роль").split(":")[0]
            await message.answer(f"Роль {target_name}: <b>{r_ru}</b>")
        game['night_actions'][uid] = {'role': my_role, 'target': target_id}
        await message.answer(f"Вы выбрали: {target_name}. Ждем остальных...")
        
        needed = sum(1 for p in game['players'].values() if p['alive'] and p['role'] in ['mafia', 'sheriff', 'beauty', 'trickster'])
        if len(game['night_actions']) >= needed: await end_night(gid)

async def end_night(gid):
    game = games.get(gid)
    if not game: return
    if game.get('night_timer_task'): game['night_timer_task'].cancel(); game['night_timer_task'] = None
    if game.get('processing_night'): return
    game['processing_night'] = True
    
    acts = game['night_actions']
    for p in game['players'].values(): p['blocked'] = False
    for aid, act in acts.items():
        if act['role'] == 'beauty': game['players'][act['target']]['blocked'] = True
        
    dead = set()
    sheriff_win = False
    for aid, act in acts.items():
        if game['players'][aid]['blocked']: continue 
        tgt = act['target']
        if act['role'] == 'mafia': dead.add(tgt)
        elif act['role'] == 'sheriff':
            if game['players'][tgt]['role'] == 'mafia': sheriff_win = True; dead.add(tgt)
    
    msg = "🌅 <b>УТРО</b>\n"
    for pid in dead:
        if game['players'][pid]['alive']:
            game['players'][pid]['alive'] = False
            msg += f"Убит <b>{get_name(game, pid)}</b>.\n"
    
    await broadcast(gid, msg if dead else "🌅 Утро. Никто не умер.")
    if sheriff_win: await finish(gid, "Мирные (Шериф убил мафию)!", winner="citizen"); return
    if await check_win(gid): return
    if random.random() < 0.3: await start_minigame(gid)
    else:
        game['status'] = 'day'
        for pid, p in game['players'].items():
            if p['alive']: await bot.send_message(pid, "☀️ День.", reply_markup=kb_game_day())
        asyncio.create_task(day_cycle(gid))

# --- МИНИ-ИГРЫ ---
async def start_minigame(gid):
    game = games[gid]
    game['status'] = 'minigame'
    game['muted'] = []
    m_type = random.choice(['smile', 'basket', 'words'])
    alive_pids = [p for p, d in game['players'].items() if d['alive']]
    game['minigame'] = {'type': m_type, 'players': alive_pids.copy(), 'state': {}}
    if m_type == 'smile':
        await broadcast(gid, "🕹 <b>МИНИ-ИГРА: СМАЙЛЫ</b>\nНайдите указанный смайл на клавиатуре! 3 раунда. Ошибка = МУТ.")
        for pid in alive_pids: await send_smile_task(pid, gid, 1)
    elif m_type == 'basket':
        await broadcast(gid, "🕹 <b>МИНИ-ИГРА: БАСКЕТБОЛ</b>\nПопадите в кольцо (3 попытки). Промах везде = МУТ.")
        kb = ReplyKeyboardBuilder().button(text="🏀 Бросок").as_markup(resize_keyboard=True)
        for pid in alive_pids: 
            game['minigame']['state'][pid] = 0
            await bot.send_message(pid, "Бросай!", reply_markup=kb)
    elif m_type == 'words':
        let = random.choice("АБВГДЕКЛМНОПРСТ")
        game['minigame']['state'] = {'letter': let, 'used': [], 'order': alive_pids, 'idx': 0, 'timer': time.time()+15}
        await broadcast(gid, f"🕹 <b>МИНИ-ИГРА: СЛОВА</b>\nНачинаем на букву <b>{let}</b>. 15 сек на ход. Проигрыш = МУТ.")
        await word_turn_msg(gid)
        asyncio.create_task(words_timer(gid))

async def send_smile_task(pid, gid, level):
    target = random.choice(EMOJIS)
    pool = random.sample(EMOJIS, 15)
    if target not in pool: pool[0] = target
    random.shuffle(pool)
    games[gid]['minigame']['state'][pid] = {'lvl': level, 'target': target}
    b = ReplyKeyboardBuilder()
    for e in pool: b.button(text=e)
    b.adjust(4)
    await bot.send_message(pid, f"Раунд {level}/3. Найди: {target}", reply_markup=b.as_markup(resize_keyboard=True))

@dp.message(lambda m: m.text in EMOJIS)
async def smile_check(message: types.Message):
    uid = message.from_user.id
    gid, game = get_game(uid)
    if not game or game.get('status') != 'minigame' or game['minigame']['type'] != 'smile': return
    st = game['minigame']['state'].get(uid)
    if not st: return
    if message.text == st['target']:
        if st['lvl'] >= 3: await message.answer("✅ Пройдено!", reply_markup=kb_game_day()); finish_minigame_player(gid, uid, passed=True)
        else: await send_smile_task(uid, gid, st['lvl']+1)
    else: await message.answer("❌ Ошибка! У вас МУТ.", reply_markup=kb_game_day()); finish_minigame_player(gid, uid, passed=False)

@dp.message(F.text == "🏀 Бросок")
async def basket_check(message: types.Message):
    uid = message.from_user.id
    gid, game = get_game(uid)
    if not game or game.get('status') != 'minigame' or game['minigame']['type'] != 'basket': return
    res = await message.answer_dice("🏀")
    await asyncio.sleep(3)
    success = res.dice.value >= 4
    attempts = game['minigame']['state'].get(uid, 0) + 1
    game['minigame']['state'][uid] = attempts
    if success: await message.answer("✅ Попал! Пройдено.", reply_markup=kb_game_day()); finish_minigame_player(gid, uid, passed=True)
    elif attempts >= 3: await message.answer("❌ 3 промаха. МУТ.", reply_markup=kb_game_day()); finish_minigame_player(gid, uid, passed=False)
    else: await message.answer(f"Промах. Попытка {attempts}/3")

async def word_turn_msg(gid):
    game = games.get(gid)
    if not game: return
    st = game['minigame']['state']
    if not st['order']: return
    pid = st['order'][st['idx']]
    st['timer'] = time.time() + 15
    await broadcast(gid, f"👉 Ход <b>{get_name(games[gid], pid)}</b>. Буква: <b>{st['letter']}</b>")

async def words_timer(gid):
    while games.get(gid) and games[gid]['status'] == 'minigame':
        st = games[gid]['minigame']['state']
        if time.time() > st['timer']:
            if not st['order']: break
            loser = st['order'][st['idx']]
            await broadcast(gid, f"⏰ {get_name(games[gid], loser)} не успел! МУТ.")
            games[gid]['muted'].append(loser)
            st['order'].pop(st['idx'])
            if len(st['order']) < 1: end_minigame_global(gid); return
            st['idx'] %= len(st['order'])
            await word_turn_msg(gid)
        await asyncio.sleep(1)

def finish_minigame_player(gid, uid, passed):
    game = games[gid]
    if not passed: game['muted'].append(uid)
    if uid in game['minigame']['players']: game['minigame']['players'].remove(uid)
    if not game['minigame']['players']: end_minigame_global(gid)

def end_minigame_global(gid):
    game = games[gid]
    game['status'] = 'day'
    asyncio.create_task(restore_day(gid))

async def restore_day(gid):
    await broadcast(gid, "☀️ Мини-игры окончены. Продолжаем день!")
    game = games[gid]
    for pid in game['players']:
        if game['players'][pid]['alive']: await bot.send_message(pid, "Меню:", reply_markup=kb_game_day())
    asyncio.create_task(day_cycle(gid))

# --- ФИНАЛ ---
async def check_win(gid):
    g = games[gid]
    m = sum(1 for p in g['players'].values() if p['role'] in ['mafia', 'traitor'] and p['alive'])
    t = sum(1 for p in g['players'].values() if p['alive'])
    if m == 0: await finish(gid, "Мирные победили!", winner="citizen"); return True
    if m >= t-m: await finish(gid, "Мафия победила!", winner="mafia"); return True
    return False

async def finish(gid, txt, winner="none"):
    games[gid]['status'] = 'finished'
    summary = "\n\n🎭 <b>Роли в этой игре:</b>\n"
    
    for pid, p in games[gid]['players'].items():
        role = p['role']
        is_winner = False
        if winner == "citizen" and role in ['citizen', 'sheriff', 'beauty', 'trickster']: is_winner = True
        elif winner == "mafia" and role in ['mafia', 'traitor']: is_winner = True
            
        u = get_user(pid)
        if is_winner:
            coins = random.randint(11, 54)
            xp = random.randint(50, 250)
            u['coins'] += coins
            u['xp'] += xp
            await bot.send_message(pid, f"🏆 <b>ПОБЕДА!</b>\n+ {coins} монет 💰\n+ {xp} опыта ✨")
        else:
            coins = random.randint(1, 10)
            u['coins'] += coins
            await bot.send_message(pid, f"😞 <b>ПОРАЖЕНИЕ</b>\n+ {coins} монет 💰\nОпыт не получен.")

        if role:
            r_desc = ROLE_DESC.get(role, "Мирный")
            r_name = r_desc.split(":")[0] 
        else: r_name = "Неизвестно"
        summary += f"👤 {p['real_name']} — {r_name}\n"

    await broadcast(gid, f"🏆 {txt}{summary}")
    for pid in games[gid]['players']: await bot.send_message(pid, "Рестарт?", reply_markup=kb_replay())

@dp.message(F.text == "✅ Играть ещё раз")
async def replay(message: types.Message):
    uid = message.from_user.id
    gid, game = get_game(uid)
    if game['creator'] == uid:
        game['status'] = 'lobby'; game['votes']={}; game['muted']=[]
        for p in game['players'].values(): p['role']=None; p['alive']=True
        await broadcast(gid, "Рестарт лобби!"); await message.answer("Го", reply_markup=kb_lobby(True))

# --- ЧАТ ---
@dp.message()
async def chat_handler(message: types.Message):
    uid = message.from_user.id
    gid, game = get_game(uid)
    if not message.text: return
    text_clean = message.text.strip().upper()
    
    if game and game.get('status') == 'minigame' and game['minigame']['type'] == 'words':
        st = game['minigame']['state']
        if uid in st['order'] and uid == st['order'][st['idx']]:
            if text_clean.startswith(st['letter']) and text_clean not in st['used'] and len(text_clean)>1:
                st['used'].append(text_clean)
                st['letter'] = text_clean[-1] if text_clean[-1] not in 'ЬЪЫ' else text_clean[-2]
                st['idx'] = (st['idx']+1) % len(st['order'])
                await word_turn_msg(gid)
                return
            else: await message.answer("❌ Неверное слово/буква!"); return

    if not game: await message.answer("Неизвестная команда."); return
    if uid in game.get('muted', []): await message.answer("🤐 У вас МУТ."); return
    if game['status'] != 'lobby':
        if not game['players'][uid]['alive']: await message.answer("👻"); return
        if game['status'] == 'night': await message.answer("🤫"); return
        if game['status'] == 'minigame': return 
    name = get_name(game, uid) if game['status'] != 'lobby' else message.from_user.first_name
    await broadcast(gid, f"🗣 <b>{name}</b>: {message.text}", exclude=uid)

async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
