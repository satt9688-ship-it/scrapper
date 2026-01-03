# Copyright (C) @TheSmartBisnu
# Channel: https://t.me/itsSmartDev

import warnings
warnings.filterwarnings("ignore")

import re
import os
import asyncio
from datetime import datetime, timedelta
from urllib.parse import urlparse
from pyrogram.enums import ParseMode
from pyrogram import Client, filters
from config import API_ID, API_HASH, SESSION_STRING, BOT_TOKEN, ADMIN_IDS, DEFAULT_LIMIT, ADMIN_LIMIT

# Initialize the bot and user clients
bot = Client(
    "bot_session",
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN,
    workers=1000,
    parse_mode=ParseMode.HTML
)

user = None
if SESSION_STRING:
    user = Client(
        "user_session",
        session_string=SESSION_STRING,
        api_id=API_ID,
        api_hash=API_HASH,
        workers=1000
    )

def remove_duplicates(messages):
    unique_messages = list(set(messages))
    duplicates_removed = len(messages) - len(unique_messages)
    return unique_messages, duplicates_removed

def parse_date_argument(date_arg):
    date_arg = date_arg.lower()
    
    if date_arg == 'today':
        end_date = datetime.now()
        start_date = end_date.replace(hour=0, minute=0, second=0, microsecond=0)
        return start_date, end_date
    
    elif date_arg == 'yesterday':
        end_date = datetime.now() - timedelta(days=1)
        end_date = end_date.replace(hour=23, minute=59, second=59, microsecond=999999)
        start_date = end_date.replace(hour=0, minute=0, second=0, microsecond=0)
        return start_date, end_date
    
    elif date_arg.endswith('d'):
        days = int(date_arg[:-1])
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)
        return start_date, end_date
    
    else:
        try:
            date_formats = ['%Y-%m-%d', '%d-%m-%Y', '%d/%m/%Y', '%m/%d/%Y']
            for fmt in date_formats:
                try:
                    start_date = datetime.strptime(date_arg, fmt)
                    end_date = start_date.replace(hour=23, minute=59, second=59, microsecond=999999)
                    start_date = start_date.replace(hour=0, minute=0, second=0, microsecond=0)
                    return start_date, end_date
                except ValueError:
                    continue
        except:
            pass
    
    return None, None

async def scrape_messages(client, chat_id, limit, start_number=None, date_filter=None):
    messages = []
    count = 0
    pattern = r'\d{16}\D*\d{2}\D*\d{2,4}\D*\d{3,4}'
    
    start_date = None
    end_date = None
    if date_filter:
        start_date, end_date = parse_date_argument(date_filter)
    
    # Check if user client is available
    if not client:
        return []
    
    # Get total messages first to know the limit
    total_messages = 0
    try:
        async for message in client.get_chat_history(chat_id, limit=1):
            total_messages = 1
    except Exception as e:
        print(f"Error getting chat history: {e}")
        return []
    
    # Search through messages
    offset_date = None
    if start_date:
        offset_date = end_date  # Start from end_date and go backwards
    
    try:
        async for message in client.search_messages(
            chat_id=chat_id,
            query="",  # Empty query to get all messages
            limit=limit * 10,  # Get more messages to filter
            offset_date=offset_date
        ):
            if count >= limit:
                break
            
            # Apply date filter
            if start_date and end_date:
                message_date = message.date.replace(tzinfo=None) if message.date else None
                if not message_date or not (start_date <= message_date <= end_date):
                    continue
            
            text = message.text if message.text else message.caption
            if text:
                matched_messages = re.findall(pattern, text)
                if matched_messages:
                    formatted_messages = []
                    for matched_message in matched_messages:
                        extracted_values = re.findall(r'\d+', matched_message)
                        if len(extracted_values) == 4:
                            card_number, mo, year, cvv = extracted_values
                            year = year[-2:]
                            formatted_messages.append(f"{card_number}|{mo}|{year}|{cvv}")
                    messages.extend(formatted_messages)
                    count += len(formatted_messages)
    except Exception as e:
        print(f"Error during scraping: {e}")
        return []
    
    if start_number:
        messages = [msg for msg in messages if msg.startswith(start_number)]
    
    messages = messages[:limit]
    return messages

@bot.on_message(filters.command(["start"]))
async def start_cmd(client, message):
    await message.reply_text(
        "<b>👋 Hello! I'm CC Scraper Bot</b>\n\n"
        "<b>Usage:</b> <code>/scr channel amount [start_number] [date_filter]</code>\n\n"
        "<b>Example:</b>\n"
        "<code>/scr @channel 100</code>\n"
        "<code>/scr @channel 50 4 today</code>\n"
        "<code>/scr @channel 100 4 7d</code>"
    )

@bot.on_message(filters.command(["scr"]))
async def scr_cmd(client, message):
    args = message.text.split()[1:]
    
    if len(args) < 2:
        help_text = """
<b>📋 Usage:</b>
<code>/scr channel amount [start_number] [date_filter]</code>

<b>📌 Parameters:</b>
• <b>channel</b> - Channel username or link
• <b>amount</b> - Number of cards to scrape
• <b>start_number</b> - (Optional) Filter by card starting digits
• <b>date_filter</b> - (Optional) Filter by date

<b>📅 Date Formats:</b>
• <code>today</code> - Today's messages
• <code>yesterday</code> - Yesterday's messages
• <code>7d</code> - Last 7 days
• <code>30d</code> - Last 30 days
• <code>2024-01-15</code> - Specific date (YYYY-MM-DD)

<b>📝 Examples:</b>
<code>/scr @my_channel 100</code>
<code>/scr @my_channel 50 4</code>
<code>/scr @my_channel 100 4 today</code>
"""
        await message.reply_text(help_text)
        return
    
    channel_identifier = args[0]
    limit = int(args[1])
    
    max_lim = ADMIN_LIMIT if message.from_user.id in ADMIN_IDS else DEFAULT_LIMIT
    if limit > max_lim:
        await message.reply_text(f"<b>Sorry Bro! Amount over Max limit is {max_lim} ❌</b>")
        return
    
    start_number = None
    date_filter = None
    
    if len(args) >= 3:
        if args[2].isdigit() and len(args[2]) in [1, 2, 3, 4]:
            start_number = args[2]
            if len(args) >= 4:
                date_filter = args[3]
        else:
            date_filter = args[2]
    
    parsed_url = urlparse(channel_identifier)
    channel_username = parsed_url.path.lstrip('/') if parsed_url.scheme else channel_identifier
    
    if not user:
        await message.reply_text("<b>❌ User session not configured. Check SESSION_STRING in config.py</b>")
        return
    
    try:
        chat = await user.get_chat(channel_username)
        channel_name = chat.title
    except Exception as e:
        await message.reply_text(f"<b>❌ Error: {str(e)}</b>")
        return
    
    progress_msg = f"<b>🔍 Scraping in progress..."
    if date_filter:
        progress_msg += f"\n📅 Date Filter: {date_filter}</b>"
    else:
        progress_msg += "</b>"
    
    temporary_msg = await message.reply_text(progress_msg)
    
    try:
        scrapped_results = await scrape_messages(user, chat.id, limit, start_number, date_filter)
        unique_messages, duplicates_removed = remove_duplicates(scrapped_results)
        
        if unique_messages:
            file_name = f"x{len(unique_messages)}_{channel_name.replace(' ', '_')}"
            if date_filter:
                file_name += f"_{date_filter}"
            file_name += ".txt"
            
            with open(file_name, 'w') as f:
                f.write("\n".join(unique_messages))
            
            with open(file_name, 'rb') as f:
                caption = (
                    f"<b>✅ CC Scrapped Successfully</b>\n"
                    f"<b>━━━━━━━━━━━━━━━━</b>\n"
                    f"<b>📌 Source:</b> <code>{channel_name}</code>\n"
                    f"<b>🔢 Amount:</b> <code>{len(unique_messages)}</code>\n"
                )
                
                if start_number:
                    caption += f"<b>🎯 Start With:</b> <code>{start_number}</code>\n"
                
                if date_filter:
                    caption += f"<b>📅 Date Filter:</b> <code>{date_filter}</code>\n"
                
                caption += (
                    f"<b>🚫 Duplicates Removed:</b> <code>{duplicates_removed}</code>\n"
                    f"<b>━━━━━━━━━━━━━━━━</b>\n"
                    f"<b>🛠 Card-Scrapper By: <a href='https://t.me/itsSmartDev'>Smart Dev</a></b>\n"
                )
                
                await temporary_msg.delete()
                await client.send_document(message.chat.id, f, caption=caption)
            
            os.remove(file_name)
        else:
            await temporary_msg.delete()
            error_msg = "<b>❌ No Credit Cards Found"
            if date_filter:
                error_msg += f" with date filter: {date_filter}"
            error_msg += "</b>"
            await client.send_message(message.chat.id, error_msg)
            
    except Exception as e:
        await temporary_msg.delete()
        await client.send_message(message.chat.id, f"<b>❌ Error during scraping: {str(e)}</b>")

async def main():
    await bot.start()
    if user:
        await user.start()
    print("✅ Bot is running...")
    await asyncio.Event().wait()

if __name__ == "__main__":
    # Run the bot with user client
    asyncio.run(main())