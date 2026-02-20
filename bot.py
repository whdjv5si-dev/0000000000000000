import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes
import yt_dlp
import os
import json
import requests
from datetime import datetime
import re

# إعداد التسجيل
logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

# التوكن ومعرف المشرف
TOKEN = "8426676112:AAGZPTEm-Pgu3SeJnRQ1nj92USwf_PG_5Lg"  # ضع توكن البوت هنا
ADMIN_ID = "8491314169"  # ضع معرفك هنا

# ملفات التخزين
USERS_FILE = "users.json"

# رصيد المشرف
ADMIN_BALANCE = 999999

# القنوات المطلوبة للاشتراك
REQUIRED_CHANNELS = [
    {'username': '@your_channel_1', 'name': 'قناة العروض 📢'},
    {'username': '@your_channel_2', 'name': 'قناة الأخبار 📰'},
    {'username': '@your_channel_3', 'name': 'قناة التحديثات 💻'}
]

# أسعار التحميل
PRICES = {
    'youtube': 1,    # يوتيوب = 1 نقطة
    'facebook': 1,   # فيسبوك = 1 نقطة
    'tiktok': 0      # تيك توك مجاني (0 نقطة)
}

# تحميل بيانات المستخدمين
def load_users():
    if os.path.exists(USERS_FILE):
        with open(USERS_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}

def save_users(users):
    with open(USERS_FILE, 'w', encoding='utf-8') as f:
        json.dump(users, f, ensure_ascii=False, indent=4)

# التحقق من صحة رابط يوتيوب
def is_youtube_url(url):
    patterns = [
        r'(https?://)?(www\.)?(youtube|youtu|youtube-nocookie)\.(com|be)/.+',
        r'(https?://)?(www\.)?youtube\.com/watch\?v=.+',
        r'(https?://)?(www\.)?youtu\.be/.+'
    ]
    return any(re.match(pattern, url) for pattern in patterns)

# التحقق من صحة رابط فيسبوك
def is_facebook_url(url):
    patterns = [
        r'(https?://)?(www\.)?facebook\.com/.+',
        r'(https?://)?(www\.)?fb\.com/.+',
        r'(https?://)?(www\.)?fb\.watch/.+'
    ]
    return any(re.match(pattern, url) for pattern in patterns)

# التحقق من صحة رابط تيك توك
def is_tiktok_url(url):
    patterns = [
        r'(https?://)?(www\.)?tiktok\.com/.+',
        r'(https?://)?(www\.)?tiktok\.com/@.+',
        r'(https?://)?(www\.)?vm\.tiktok\.com/.+'
    ]
    return any(re.match(pattern, url) for pattern in patterns)

# تحميل فيديو من يوتيوب (نسخة معدلة بدون ffmpeg)
async def download_youtube(url, quality='720'):
    try:
        # خيارات تحميل متوافقة بدون ffmpeg
        ydl_opts = {
            'format': 'best[height<=720]',  # تحميل فيديو مدمج بالفيديو والصوت
            'outtmpl': 'downloads/%(title)s.%(ext)s',
        }
        
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            filename = ydl.prepare_filename(info)
            return {'success': True, 'file': filename, 'title': info.get('title', 'فيديو')}
            
    except Exception as e:
        return {'success': False, 'error': str(e)}

# تحميل فيديو من فيسبوك
async def download_facebook(url):
    try:
        ydl_opts = {
            'format': 'best',
            'outtmpl': 'downloads/%(title)s_facebook.%(ext)s',
        }
        
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            filename = ydl.prepare_filename(info)
            return {'success': True, 'file': filename, 'title': info.get('title', 'فيديو فيسبوك')}
    except Exception as e:
        return {'success': False, 'error': str(e)}

# تحميل فيديو من تيك توك (بدون علامة مائية)
async def download_tiktok(url):
    try:
        # استخدام API خارجي للحصول على فيديو بدون علامة مائية
        api_url = f"https://api.tiktokmate.cc/download?url={url}"
        response = requests.get(api_url)
        
        if response.status_code == 200:
            data = response.json()
            video_url = data.get('video_url', '')
            if video_url:
                # تحميل الفيديو
                video_response = requests.get(video_url)
                filename = f"downloads/tiktok_{datetime.now().timestamp()}.mp4"
                
                with open(filename, 'wb') as f:
                    f.write(video_response.content)
                
                return {'success': True, 'file': filename, 'title': 'تيك توك'}
        
        # إذا فشل API، استخدم yt-dlp
        ydl_opts = {
            'format': 'best',
            'outtmpl': 'downloads/%(title)s_tiktok.%(ext)s',
        }
        
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            filename = ydl.prepare_filename(info)
            return {'success': True, 'file': filename, 'title': info.get('title', 'تيك توك')}
            
    except Exception as e:
        return {'success': False, 'error': str(e)}

# التحقق من الاشتراك في القنوات
async def check_channels_subscription(update: Update, context: ContextTypes.DEFAULT_TYPE, user_id):
    users = load_users()
    
    # المشرف لا يحتاج للتحقق
    if user_id == ADMIN_ID:
        return True
    
    # إذا كان المستخدم مشترك سابقاً وحصل على نقاط
    if user_id in users and users[user_id].get('verified', False):
        return True
    
    not_joined = []
    
    for channel in REQUIRED_CHANNELS:
        try:
            member = await context.bot.get_chat_member(chat_id=channel['username'], user_id=user_id)
            if member.status in ['left', 'kicked']:
                not_joined.append(channel)
        except:
            not_joined.append(channel)
    
    if not_joined:
        message = "🔒 **للاستمرار في استخدام البوت، اشترك في هذه القنوات أولاً:**\n\n"
        keyboard = []
        
        for channel in not_joined:
            message += f"• {channel['name']}\n"
            keyboard.append([InlineKeyboardButton(f"✅ اشترك في {channel['name']}", url=f"https://t.me/{channel['username'][1:]}")])
        
        keyboard.append([InlineKeyboardButton("🔄 تحققت من الاشتراك", callback_data="check_subscription")])
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        await update.message.reply_text(message, parse_mode='Markdown', reply_markup=reply_markup)
        return False
    
    # إذا كان مشتركاً، أعطه نقاط
    if user_id not in users:
        users[user_id] = {
            'points': 0,
            'joined_channels': [],
            'verified': True
        }
    
    # إضافة نقاط الاشتراك
    users[user_id]['points'] += 10
    users[user_id]['verified'] = True
    save_users(users)
    
    await update.message.reply_text(f"✅ تم التحقق من الاشتراك! تم إضافة 10 نقاط إلى رصيدك.")
    return True

# دالة البدء
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    users = load_users()
    
    # تسجيل المستخدم الجديد
    if user_id not in users:
        if user_id == ADMIN_ID:
            users[user_id] = {
                'points': ADMIN_BALANCE,
                'joined_channels': [],
                'verified': True,
                'downloads': 0
            }
        else:
            users[user_id] = {
                'points': 0,
                'joined_channels': [],
                'verified': False,
                'downloads': 0
            }
        save_users(users)
    
    welcome = f"""
🎥 **مرحباً بك في بوت تحميل الفيديوهات!**

💰 **رصيدك:** {users[user_id]['points']} نقطة
🆔 **معرفك:** `{user_id}`

**📥 الخدمات المتاحة:**
• تيك توك: مجاني (بدون علامة مائية)
• يوتيوب: 1 نقطة (جودة 720p)
• فيسبوك: 1 نقطة (جودة HD)

**💎 للحصول على نقاط:**
• الاشتراك في القنوات: +10 نقاط لكل قناة
• عرض ID مجاني دائماً

**📌 الأوامر:**
/start - عرض القائمة
/balance - رصيدي
/id - عرض معرفي
/channels - قائمة القنوات
    """
    
    keyboard = [
        [InlineKeyboardButton("💰 رصيدي", callback_data="balance")],
        [InlineKeyboardButton("🆔 معرفي", callback_data="my_id")],
        [InlineKeyboardButton("💎 كسب نقاط", callback_data="earn_points")],
        [InlineKeyboardButton("📢 القنوات", callback_data="channels")]
    ]
    
    if user_id == ADMIN_ID:
        keyboard.append([InlineKeyboardButton("⚡ لوحة المشرف", callback_data="admin")])
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(welcome, parse_mode='Markdown', reply_markup=reply_markup)

# دالة عرض الرصيد
async def show_balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    user_id = str(update.effective_user.id)
    users = load_users()
    points = users.get(user_id, {}).get('points', 0)
    
    await query.message.edit_text(
        f"💰 **رصيدك الحالي:** {points} نقطة\n\n"
        f"📥 يمكنك تحميل:\n"
        f"• يوتيوب: {points // 1} فيديو\n"
        f"• فيسبوك: {points // 1} فيديو\n"
        f"• تيك توك: غير محدود (مجاني)",
        parse_mode='Markdown'
    )
    
    keyboard = [[InlineKeyboardButton("🔙 رجوع", callback_data="back")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await query.message.edit_reply_markup(reply_markup)

# دالة عرض ID
async def show_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    user_id = str(update.effective_user.id)
    
    await query.message.edit_text(
        f"🆔 **معرفك:** `{user_id}`\n\n"
        f"📌 يمكنك استخدام هذا المعرف للتواصل مع الدعم.",
        parse_mode='Markdown'
    )
    
    keyboard = [[InlineKeyboardButton("🔙 رجوع", callback_data="back")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await query.message.edit_reply_markup(reply_markup)

# دالة عرض القنوات
async def show_channels(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    message = "📢 **القنوات المطلوبة للاشتراك:**\n\n"
    keyboard = []
    
    for channel in REQUIRED_CHANNELS:
        message += f"• {channel['name']}\n"
        keyboard.append([InlineKeyboardButton(f"✅ اشترك في {channel['name']}", url=f"https://t.me/{channel['username'][1:]}")])
    
    message += "\n💰 بعد الاشتراك، اضغط على زر التحقق لتحصل على 10 نقاط!"
    
    keyboard.append([InlineKeyboardButton("🔄 تحقق من الاشتراك", callback_data="check_subscription")])
    keyboard.append([InlineKeyboardButton("🔙 رجوع", callback_data="back")])
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    await query.message.edit_text(message, parse_mode='Markdown', reply_markup=reply_markup)

# دالة التحقق من الاشتراك (من الأزرار)
async def check_subscription_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    user_id = str(update.effective_user.id)
    users = load_users()
    
    if user_id == ADMIN_ID:
        await query.message.edit_text("👑 أنت المشرف، لا تحتاج للتحقق!")
        return
    
    joined_channels = users.get(user_id, {}).get('joined_channels', [])
    new_channels = []
    
    for channel in REQUIRED_CHANNELS:
        if channel['username'] not in joined_channels:
            try:
                member = await context.bot.get_chat_member(chat_id=channel['username'], user_id=user_id)
                if member.status not in ['left', 'kicked']:
                    new_channels.append(channel)
            except:
                pass
    
    if new_channels:
        points_added = len(new_channels) * 10
        
        if user_id not in users:
            users[user_id] = {'points': 0, 'joined_channels': []}
        
        users[user_id]['points'] += points_added
        users[user_id]['verified'] = True
        
        for channel in new_channels:
            users[user_id]['joined_channels'].append(channel['username'])
        
        save_users(users)
        
        await query.message.edit_text(
            f"✅ تم إضافة {points_added} نقطة إلى رصيدك!\n"
            f"💰 رصيدك الآن: {users[user_id]['points']} نقطة"
        )
    else:
        await query.message.edit_text(
            "❌ لم يتم العثور على اشتراكات جديدة.\n"
            "تأكد من الاشتراك في القنوات ثم حاول مرة أخرى."
        )
    
    keyboard = [[InlineKeyboardButton("🔙 رجوع", callback_data="back")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await query.message.edit_reply_markup(reply_markup)

# دالة معالجة الروابط
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    url = update.message.text.strip()
    
    users = load_users()
    
    # التحقق من الاشتراك
    if not await check_channels_subscription(update, context, user_id):
        return
    
    points = users.get(user_id, {}).get('points', 0)
    
    # تحديد نوع الرابط
    if is_youtube_url(url):
        # التحقق من الرصيد
        if points < PRICES['youtube'] and user_id != ADMIN_ID:
            await update.message.reply_text(
                f"❌ **رصيدك غير كافٍ!**\n\n"
                f"تحتاج: {PRICES['youtube']} نقطة\n"
                f"رصيدك: {points} نقطة\n\n"
                f"💎 اشترك في القنوات لتحصل على نقاط:",
                parse_mode='Markdown'
            )
            return
        
        # خصم النقاط
        if user_id != ADMIN_ID:
            users[user_id]['points'] -= PRICES['youtube']
            save_users(users)
        
        await update.message.reply_text("⏳ جاري تحميل فيديو يوتيوب بجودة 720p...")
        
        result = await download_youtube(url)
        
        if result['success']:
            await update.message.reply_video(
                video=open(result['file'], 'rb'),
                caption=f"✅ تم التحميل بنجاح!\n📹 {result['title']}\n💰 الرصيد المتبقي: {users[user_id]['points']}"
            )
            # حذف الملف بعد الإرسال
            os.remove(result['file'])
        else:
            await update.message.reply_text(f"❌ فشل التحميل: {result['error']}")
            # إعادة النقاط
            if user_id != ADMIN_ID:
                users[user_id]['points'] += PRICES['youtube']
                save_users(users)
    
    elif is_facebook_url(url):
        # التحقق من الرصيد
        if points < PRICES['facebook'] and user_id != ADMIN_ID:
            await update.message.reply_text(
                f"❌ **رصيدك غير كافٍ!**\n\n"
                f"تحتاج: {PRICES['facebook']} نقطة\n"
                f"رصيدك: {points} نقطة\n\n"
                f"💎 اشترك في القنوات لتحصل على نقاط:",
                parse_mode='Markdown'
            )
            return
        
        # خصم النقاط
        if user_id != ADMIN_ID:
            users[user_id]['points'] -= PRICES['facebook']
            save_users(users)
        
        await update.message.reply_text("⏳ جاري تحميل فيديو فيسبوك بجودة HD...")
        
        result = await download_facebook(url)
        
        if result['success']:
            await update.message.reply_video(
                video=open(result['file'], 'rb'),
                caption=f"✅ تم التحميل بنجاح!\n📹 {result['title']}\n💰 الرصيد المتبقي: {users[user_id]['points']}"
            )
            os.remove(result['file'])
        else:
            await update.message.reply_text(f"❌ فشل التحميل: {result['error']}")
            if user_id != ADMIN_ID:
                users[user_id]['points'] += PRICES['facebook']
                save_users(users)
    
    elif is_tiktok_url(url):
        await update.message.reply_text("⏳ جاري تحميل فيديو تيك توك بدون علامة مائية...")
        
        result = await download_tiktok(url)
        
        if result['success']:
            await update.message.reply_video(
                video=open(result['file'], 'rb'),
                caption=f"✅ تم التحميل بنجاح!\n📹 {result['title']}"
            )
            os.remove(result['file'])
        else:
            await update.message.reply_text(f"❌ فشل التحميل: {result['error']}")
    
    else:
        await update.message.reply_text(
            "❌ **رابط غير صالح!**\n\n"
            "الروابط المدعومة:\n"
            "• يوتيوب (youtube.com, youtu.be)\n"
            "• فيسبوك (facebook.com, fb.com)\n"
            "• تيك توك (tiktok.com, vm.tiktok.com)",
            parse_mode='Markdown'
        )

# دالة معالجة الأزرار
async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    data = query.data
    
    if data == "balance":
        await show_balance(update, context)
    elif data == "my_id":
        await show_id(update, context)
    elif data == "channels":
        await show_channels(update, context)
    elif data == "check_subscription":
        await check_subscription_callback(update, context)
    elif data == "earn_points":
        await show_channels(update, context)
    elif data == "back":
        await start(update, context)

# الدالة الرئيسية
def main():
    # إنشاء مجلد التحميلات
    if not os.path.exists('downloads'):
        os.makedirs('downloads')
    
    print("🚀 بوت تحميل الفيديوهات شغال...")
    print(f"👑 المشرف: {ADMIN_ID}")
    print(f"💰 رصيد المشرف: {ADMIN_BALANCE} نقطة")
    
    app = Application.builder().token(TOKEN).build()
    
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("balance", lambda u, c: show_balance(u, c)))
    app.add_handler(CommandHandler("id", lambda u, c: show_id(u, c)))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    app.run_polling()

if __name__ == '__main__':
    main()