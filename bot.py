import discord
from discord.ext import commands
import json
import os
from datetime import datetime, timedelta

# ================== CONFIG ==================
TOKEN = os.environ.get("DISCORD_TOKEN")

# Config Order
STAFF_ROLE_ID = 1477572480653590683
CATEGORY_OPEN_ID = 1477613947350941818
CATEGORY_DONE_ID = 1477613981798629397

# Config Promo
PROMO_ROLE_ID = 1477613005196759061
PROMO_CHANNEL_ID = 1477623295917559868
PROMO_DATA_FILE = "promo_data.json"
PROMO_EXPIRE_DAYS = 3
# ============================================

# Nyalakan intent message_content agar bot bisa baca isi pesan yang di-reply
intents = discord.Intents.default()
intents.message_content = True 

bot = commands.Bot(command_prefix="!", intents=intents)

# ================== PROMO DATA ==================
def load_promo_data():
    if os.path.exists(PROMO_DATA_FILE):
        with open(PROMO_DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def save_promo_data(data):
    with open(PROMO_DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

# ================== COMMAND PUBLISH (PREFIX) ==================
@bot.command(name="publish")
async def publish(ctx, *, highlight: str = None):
    if not ctx.message.reference:
        await ctx.send("❌ Kamu harus me-reply pesan promosi yang ingin dipublish!")
        return
    if not highlight or highlight.strip() == "":
        await ctx.send("❌ Kamu harus menuliskan highlight setelah !publish, contoh: !publish akun end game")
        return
    try:
        replied_message = await ctx.channel.fetch_message(ctx.message.reference.message_id)
    except discord.NotFound:
        await ctx.send("❌ Pesan tidak ditemukan.")
        return
    promo_text = replied_message.content
    promo_attachments = [a for a in replied_message.attachments if a.size < 2*1024*1024 and a.filename.lower().endswith((".jpg", ".jpeg", ".png"))]
    if not promo_text and not promo_attachments:
        await ctx.send("❌ Pesan yang direply kosong dan tidak ada gambar.")
        return
    # Simpan info untuk re-publish (teks dan url attachment)
    promo_data = load_promo_data()
    promo_data[str(ctx.author.id)] = {
        "promo": promo_text,
        "attachments": [a.url for a in promo_attachments],
        "last_publish": datetime.utcnow().isoformat(),
        "highlight": highlight
    }
    save_promo_data(promo_data)
    # Balas di channel asal, mention user, highlight, dan channel tujuan
    tujuan = ctx.guild.get_channel(PROMO_CHANNEL_ID)
    notif_channel = ctx.guild.get_channel(1477554412405915689)
    msg = f"{ctx.author.mention} memposting akun *{highlight}* di {tujuan.mention} ayo kita cek"
    await ctx.send(msg)
    if notif_channel:
        await notif_channel.send(msg)

# ================== COMMAND RE-PUBLISH (SLASH) ==================
@bot.tree.command(name="re_publish", description="Promosikan ulang tanpa kirim ulang isi promosi")
async def re_publish(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    user = interaction.user
    guild = interaction.guild
    promo_channel = guild.get_channel(PROMO_CHANNEL_ID)
    promo_role = guild.get_role(PROMO_ROLE_ID)

    if not promo_channel or not promo_role:
        await interaction.followup.send("❌ Konfigurasi channel/role promosi salah.")
        return

    promo_data = load_promo_data()
    user_promo = promo_data.get(str(user.id))

    if not user_promo:
        await interaction.followup.send("❌ Kamu belum pernah publish promosi. Gunakan !publish dengan mereply pesan dulu.")
        return

    last_publish = datetime.fromisoformat(user_promo["last_publish"])
    if datetime.utcnow() - last_publish < timedelta(days=PROMO_EXPIRE_DAYS):
        sisa = timedelta(days=PROMO_EXPIRE_DAYS) - (datetime.utcnow() - last_publish)
        await interaction.followup.send(f"⏳ Kamu bisa re-publish setelah {sisa.days} hari {sisa.seconds//3600} jam lagi.")
        return

    user_promo["last_publish"] = datetime.utcnow().isoformat()
    promo_data[str(user.id)] = user_promo
    save_promo_data(promo_data)

    await promo_channel.send(f"{promo_role.mention} | Promosi dari {user.mention}:\n{user_promo['promo']}")
    await interaction.followup.send(f"✅ Promosi berhasil di-republish di {promo_channel.mention}")

# ================== BUTTON VIEW ORDER ==================
class CloseOrder(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="🔒 Selesaikan Order",
        style=discord.ButtonStyle.danger,
        custom_id="tombol_close_order_v1"
    )
    async def close(self, interaction: discord.Interaction, button: discord.ui.Button):
        guild = interaction.guild
        staff_role = guild.get_role(STAFF_ROLE_ID)
        done_category = guild.get_channel(CATEGORY_DONE_ID)

        if staff_role not in interaction.user.roles:
            await interaction.response.send_message("❌ Hanya staff yang bisa menutup order", ephemeral=True)
            return

        await interaction.channel.set_permissions(guild.default_role, view_channel=False)

        if done_category:
            await interaction.channel.edit(category=done_category)

        await interaction.channel.send("✅ **Order telah diselesaikan & channel dikunci**")
        self.stop()
        await interaction.response.send_message("Order ditutup", ephemeral=True)

# ================== COMMAND ORDER (SLASH) ==================
@bot.tree.command(name="order", description="Buat order baru")
async def order(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    guild = interaction.guild
    user = interaction.user
    staff_role = guild.get_role(STAFF_ROLE_ID)
    open_category = guild.get_channel(CATEGORY_OPEN_ID)

    if not staff_role or not open_category:
        await interaction.followup.send("❌ Konfigurasi Role/Category salah.")
        return

    overwrites = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
        user: discord.PermissionOverwrite(view_channel=True, send_messages=True),
        staff_role: discord.PermissionOverwrite(view_channel=True, send_messages=True),
    }

    channel = await guild.create_text_channel(
        name=f"order-{user.name}",
        category=open_category,
        overwrites=overwrites
    )

    await channel.send(
        f"🛒 **ORDER BARU**\n\n"
        f"👤 Pembeli: {user.mention}\n"
        f"🛠️ Staff: {staff_role.mention}\n\n"
        f"📌 **PRICELIST**\n"
        f"- Silahkan kunjungi website: https://enigmastore.carrd.co/ \n\n"
        f"Silakan lanjutkan transaksi 👇",
        view=CloseOrder()
    )
    await interaction.followup.send(f"✅ Order berhasil dibuat: {channel.mention}")

# ================== SLASH COMMAND MENU ==================
@bot.tree.command(name="menu", description="Tampilkan daftar menu dan cara menggunakan bot")
async def menu(interaction: discord.Interaction):
    menu_text = (
        "**Menu & Cara Menggunakan Bot**\n"
        "\n"
        "1. `/menu`\n"
        "   Menampilkan daftar menu dan cara menggunakan bot.\n"
        "2. `/order`\n"
        "   Melakukan pemesanan produk. Contoh: `/order`\n"
        "3. `!publish`\n"
        "   Untuk mempublikasikan akun yang di jual. Contoh: `!publish akun endgame`\n"
        "4. `/re_publish`\n"
        "   Untuk mempublikasikan ulang akun yang sudah dipublikasikan sebelumnya. Contoh: `/re_publish`\n"
        "\n"
        "**Cara Menggunakan:**\n"
        "- Ketik perintah sesuai menu di atas pada chat Discord.\n"
        "- Ikuti petunjuk yang diberikan oleh bot.\n"
        "- Untuk bantuan lebih lanjut, hubungi admin."
    )
    await interaction.response.send_message(menu_text, ephemeral=False)
# ================== BOT READY ==================
@bot.event
async def on_ready():
    bot.add_view(CloseOrder())
    await bot.tree.sync()
    print(f"✅ Bot aktif sebagai {bot.user}")

# ================== RUN ==================
bot.run(TOKEN)