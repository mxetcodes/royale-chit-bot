import random
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

# Logging setup to check bot status in terminal
logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

# ⚠️ BOT TOKEN: Put your token here from @BotFather
TOKEN = "8915159501:AAEW4Kkje7EeVr9b5ImKP-gni_WtE_u7UL0"

# Global dictionary to track multiple group games simultaneously
games = {}

async def start_game_logic(chat_id, context: ContextTypes.DEFAULT_TYPE, message_obj=None, edit=False):
    """Initializes the game lobby and data structure for the group."""
    games[chat_id] = {
        "status": "join",
        "current_round": 1,
        "max_rounds": 10,
        "players": {},  # Stores {user_id: Telegram_First_Name}
        "scores": {},   # Stores {user_id: Total_Points}
        "roles": {},    # Stores current round roles
        "king_id": None,
        "police_id": None,
        "thief_id": None,
        "queen_id": None
    }
    
    welcome_text = (
        "🏟️ 👑 **ROYALE CHIT ARENA** 👑 🏟️\n\n"
        "Welcome to the grand stadium of childhood paper-chit guessing games!\n\n"
        "📋 **GAME RULES & INFO:**\n"
        "1. 👥 **4 Players:** Exactly 4 warriors needed to enter the arena.\n"
        "2. 🔄 **10 Rounds Match:** The battle runs for 10 full rounds to decide the true champion!\n"
        "3. 🃏 **Roles:** King (1000 pts), Queen (800 pts), Police (500/0 pts), Thief (500/0 pts).\n"
        "4. 👀 **The Twist:** Only the **KING** is revealed. Secret Police must hunt down the Thief among the remaining 3 players.\n\n"
        "👇 **Click the button below to ENTER the arena!**"
    )
    
    keyboard = [[InlineKeyboardButton("📝 Enter Arena (0/4)", callback_data="join_game")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    if edit and message_obj:
        await message_obj.edit_text(welcome_text, reply_markup=reply_markup, parse_mode="Markdown")
    else:
        await context.bot.send_message(chat_id=chat_id, text=welcome_text, reply_markup=reply_markup, parse_mode="Markdown")

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Triggered when someone types /start in the group chat."""
    chat_id = update.effective_chat.id
    await start_game_logic(chat_id, context, update.message, edit=False)

async def join_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handles the 4 players joining the arena via button click."""
    query = update.callback_query
    chat_id = query.message.chat_id
    user_id = query.from_user.id
    telegram_name = query.from_user.first_name # Captures actual Telegram display name

    if chat_id not in games or games[chat_id]["status"] != "join":
        await query.answer("❌ No active arena session. Click 'Start New Game' or type /start!", show_alert=True)
        return

    game = games[chat_id]

    # Add player to list if not already inside
    if user_id not in game["players"]:
        if len(game["players"]) >= 4:
            await query.answer("📋 The Arena is already full!", show_alert=True)
            return
            
        game["players"][user_id] = telegram_name
        game["scores"][user_id] = 0
        await query.answer(f"Welcome to the Arena, {telegram_name}!")
    else:
        await query.answer("You are already inside the Arena!", show_alert=True)
        return

    current_players = list(game["players"].values())
    players_list_str = "\n".join([f"⚔️ {p}" for p in current_players])
    
    keyboard = [[InlineKeyboardButton(f"📝 Enter Arena ({len(current_players)}/4)", callback_data="join_game")]]
    
    text = (
        "🏟️ 👑 **ROYALE CHIT ARENA** 👑 🏟️\n\n"
        f"🎮 **Warriors Checked In ({len(current_players)}/4):**\n{players_list_str}"
    )
    
    # If 4 players have joined, automatically lock and start the match
    if len(current_players) == 4:
        game["status"] = "playing"
        await query.edit_message_text(text + f"\n\n🚀 **Arena Full! Shuffling chits for Round {game['current_round']}/10...**", parse_mode="Markdown")
        await start_round(chat_id, context)
    else:
        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

async def start_round(chat_id, context: ContextTypes.DEFAULT_TYPE):
    """Distributes roles randomly and triggers the interrogation phase."""
    game = games[chat_id]
    player_ids = list(game["players"].keys())
    random.shuffle(player_ids)
    
    # Randomly map roles to the 4 joined IDs
    roles_list = ["King", "Queen", "Police", "Thief"]
    game["roles"] = {roles_list[i]: player_ids[i] for i in range(4)}
    
    game["king_id"] = game["roles"]["King"]
    game["queen_id"] = game["roles"]["Queen"]
    game["police_id"] = game["roles"]["Police"]
    game["thief_id"] = game["roles"]["Thief"]
    
    king_name = game["players"][game["king_id"]]
    
    # Suspect pool includes everyone except the secret Police themselves
    suspects = [game["king_id"], game["queen_id"], game["thief_id"]]
    random.shuffle(suspects)
    
    # Generate guess buttons for the 3 suspects
    keyboard = [
        [InlineKeyboardButton(game["players"][uid], callback_data=f"guess_{uid}") for uid in suspects]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await context.bot.send_message(
        chat_id=chat_id,
        text=f"⚔️ **ROUND {game['current_round']} / {game['max_rounds']}** ⚔️\n\n"
             f"👑 **The King is:** {king_name} (+1000 pts)\n\n"
             f"👮‍♂️ **POLICE INTERROGATION:**\n"
             f"The secret Police must tap the button of the **Thief** below!\n"
             f"*(Buttons will only respond to the real secret Police)*",
        reply_markup=reply_markup,
        parse_mode="Markdown"
    )

async def guess_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Processes the Police's guess, calculates points, and triggers leaderboard."""
    query = update.callback_query
    chat_id = query.message.chat_id
    clicker_id = query.from_user.id
    
    if chat_id not in games or games[chat_id]["status"] != "playing":
        return
        
    game = games[chat_id]
    
    # Kick out non-police clickers softly
    if clicker_id != game["police_id"]:
        await query.answer("👮‍♂️ Access Denied! Only the secret Police can lock this guess.", show_alert=True)
        return
        
    await query.answer()
    
    guessed_id = int(query.data.split("_")[1])
    thief_id = game["thief_id"]
    police_id = game["police_id"]
    king_id = game["king_id"]
    queen_id = game["queen_id"]
    
    thief_name = game["players"][thief_id]
    police_name = game["players"][police_id]
    queen_name = game["players"][queen_id]
    
    # Point Assignment Engine
    if guessed_id == thief_id:
        result_text = f"✅ **BUSTED!**\nPolice **{police_name}** successfully caught Thief **{thief_name}**! 👮‍♂️🚨"
        game["scores"][king_id] += 1000
        game["scores"][queen_id] += 800
        game["scores"][police_id] += 500
        game["scores"][thief_id] += 0
    else:
        result_text = f"❌ **HEIST SUCCESSFUL!**\nPolice **{police_name}** guessed wrong. Thief **{thief_name}** escaped! 🥷💰"
        game["scores"][king_id] += 1000
        game["scores"][queen_id] += 800
        game["scores"][police_id] += 0
        game["scores"][thief_id] += 500

    # Role summary for the end of the round
    identities = (
        f"👑 **King:** {game['players'][king_id]}\n"
        f"👸 **Queen:** {queen_name}\n"
        f"👮‍♂️ **Police:** {police_name}\n"
        f"🥷 **Thief:** {thief_name}\n"
    )

    # Sort leaderboard live based on score values descending
    sorted_scores = sorted(game["scores"].items(), key=lambda x: x[1], reverse=True)
    scoreboard_str = "\n".join([f"🏅 {game['players'][uid]}: {score} pts" for uid, score in sorted_scores])

    # End of entire match (10 Rounds Finished)
    if game["current_round"] >= game["max_rounds"]:
        game["status"] = "ended"
        champion_id = sorted_scores[0][0]
        champion_name = game["players"][champion_id]
        
        # Fresh loop button
        keyboard = [[InlineKeyboardButton("🔄 Start New Game 🔄", callback_data="restart_game")]]
        
        final_text = (
            f"{result_text}\n\n"
            f"🎭 **Round {game['current_round']} Roles:**\n{identities}\n"
            f"🏆 **FINAL ARENA LEADERBOARD:**\n{scoreboard_str}\n\n"
            f"👑 🎉 **🏆 Royale Chit Arena Champion: {champion_name} 🏆** 🎉 👑\n\n"
            f"Want to rule the arena again? Click below to start a new tournament!"
        )
        await query.edit_message_text(text=final_text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
    else:
        # Proceed to next round counter
        game["current_round"] += 1
        keyboard = [[InlineKeyboardButton(f"🚀 Start Round {game['current_round']}/10", callback_data="next_round")]]
        
        round_end_text = (
            f"{result_text}\n\n"
            f"🎭 **Round {game['current_round']-1} Roles:**\n{identities}\n"
            f"📊 **Arena Leaderboard (After Round {game['current_round']-1}/10):**\n{scoreboard_str}\n\n"
            f"Any player can click below to trigger the next round!"
        )
        await query.edit_message_text(text=round_end_text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

async def next_round_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Flushes previous round card and prompts the next round interface."""
    query = update.callback_query
    chat_id = query.message.chat_id
    
    if chat_id not in games or games[chat_id]["status"] != "playing":
        await query.answer("No active game round to advance.", show_alert=True)
        return
        
    await query.answer()
    await query.message.delete() # Cleans up group chat logs
    await start_round(chat_id, context)

async def restart_game_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Instantly spins up a new registration screen from the tournament end message button."""
    query = update.callback_query
    chat_id = query.message.chat_id
    await query.answer("Opening the Arena gates for a fresh match!")
    await start_game_logic(chat_id, context, query.message, edit=True)

def main():
    """Builds and fires up the Bot application."""
    app = Application.builder().token(TOKEN).build()
    
    # Assign actions to event filters
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(join_callback, pattern="^join_game$"))
    app.add_handler(CallbackQueryHandler(guess_callback, pattern="^guess_"))
    app.add_handler(CallbackQueryHandler(next_round_callback, pattern="^next_round$"))
    app.add_handler(CallbackQueryHandler(restart_game_callback, pattern="^restart_game$"))
    
    print("Royale Chit Arena is officially live and ready for battle... 🏟️")
    app.run_polling()

if __name__ == "__main__":
    main()