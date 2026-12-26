import os
import sys
import threading
import tkinter as tk
from tkinter import messagebox, scrolledtext
import subprocess
import asyncio
import discord
from discord.ext import commands
from discord.ui import Button, View
import pystray
from PIL import Image, ImageDraw

CONFIG_FILE = "config.txt"

# --- ฟังก์ชันจัดการการตั้งค่า ---
def load_config():
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            lines = f.read().splitlines()
            if len(lines) >= 2:
                return lines[0].strip(), int(lines[1].strip())
    return "", 0

def save_config(token, channel_id):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        f.write(f"{token}\n{channel_id}")

# --- ฟังก์ชันสั่งปิด/รีสตาร์ทคอมพิวเตอร์ ---
def trigger_shutdown():
    shutdown_path = os.path.join(os.environ.get("SystemRoot", "C:\\Windows"), "System32", "shutdown.exe")
    subprocess.Popen([shutdown_path, "/s", "/t", "5"])

def trigger_restart():
    shutdown_path = os.path.join(os.environ.get("SystemRoot", "C:\\Windows"), "System32", "shutdown.exe")
    subprocess.Popen([shutdown_path, "/r", "/t", "5"])

# --- หน้าต่าง GUI หลักและการควบคุมบอท ---
class ControlView(View):
    def __init__(self, app_gui):
        super().__init__(timeout=None)
        self.app_gui = app_gui

    @discord.ui.button(label="ปิดคอมพิวเตอร์ (Shutdown)", style=discord.ButtonStyle.danger, custom_id="btn_shutdown")
    async def shutdown_button(self, interaction: discord.Interaction, button: Button):
        await interaction.response.send_message("⚠️ กำลังสั่งปิดคอมพิวเตอร์ใน 5 วินาที...", ephemeral=True)
        self.app_gui.log("ได้รับคำสั่ง Shutdown ผ่าน Discord")
        trigger_shutdown()

    @discord.ui.button(label="รีสตาร์ทคอมพิวเตอร์ (Restart)", style=discord.ButtonStyle.secondary, custom_id="btn_restart")
    async def restart_button(self, interaction: discord.Interaction, button: Button):
        await interaction.response.send_message("🔄 กำลังสั่งรีสตาร์ทคอมพิวเตอร์ใน 5 วินาที...", ephemeral=True)
        self.app_gui.log("ได้รับคำสั่ง Restart ผ่าน Discord")
        trigger_restart()

class BotApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Discord PC Control Bot")
        self.root.geometry("450x400")
        self.root.resizable(False, False)
        
        # ปิดหน้าต่างให้ยุบลง Tray แทน
        self.root.protocol("WM_DELETE_WINDOW", self.hide_window)

        TOKEN, CHANNEL_ID = load_config()
        self.token_var = tk.StringVar(value=TOKEN)
        self.channel_var = tk.StringVar(value=str(CHANNEL_ID) if CHANNEL_ID else "")

        self.create_widgets()
        
        self.bot = None
        self.bot_thread = None
        self.loop = None
        self.tray_icon = None

        if TOKEN and CHANNEL_ID:
            self.start_bot_thread()
            self.root.after(1000, self.hide_window)

    def create_widgets(self):
        # Frame ตั้งค่า
        frame_config = tk.LabelFrame(self.root, text=" ตั้งค่า Discord ", font=("Arial", 10, "bold"), padx=10, pady=10)
        frame_config.pack(fill="x", padx=10, pady=10)

        tk.Label(frame_config, text="Bot Token:").grid(row=0, column=0, sticky="w", pady=2)
        self.entry_token = tk.Entry(frame_config, textvariable=self.token_var, width=35, show="*")
        self.entry_token.grid(row=0, column=1, pady=2)

        tk.Label(frame_config, text="Channel ID:").grid(row=1, column=0, sticky="w", pady=2)
        self.entry_channel = tk.Entry(frame_config, textvariable=self.channel_var, width=35)
        self.entry_channel.grid(row=1, column=1, pady=2)

        # เปลี่ยนปุ่มเป็น "บันทึกและอัปเดตบอททันที" (ไม่ต้องปิดโปรแกรม)
        tk.Button(frame_config, text="บันทึกและอัปเดตบอททันที", bg="#4CAF50", fg="white", font=("Arial", 9, "bold"), command=self.save_and_update_bot).grid(row=2, column=0, columnspan=2, pady=8)

        # Frame สถานะและ Log
        frame_status = tk.LabelFrame(self.root, text=" สถานะการทำงาน ", font=("Arial", 10, "bold"), padx=10, pady=10)
        frame_status.pack(fill="both", expand=True, padx=10, pady=5)

        self.log_area = scrolledtext.ScrolledText(frame_status, width=50, height=10, state="disabled", font=("Consolas", 9))
        self.log_area.pack(fill="both", expand=True)

        # ปุ่มควบคุมด้านล่าง
        frame_btn = tk.Frame(self.root)
        frame_btn.pack(fill="x", padx=10, pady=10)
        tk.Button(frame_btn, text="ซ่อนไปที่ System Tray", bg="#2196F3", fg="white", command=self.hide_window).pack(side="left", fill="x", expand=True, padx=2)

    def log(self, message):
        self.log_area.config(state="normal")
        self.log_area.insert(tk.END, message + "\n")
        self.log_area.see(tk.END)
        self.log_area.config(state="disabled")

    def save_and_update_bot(self):
        t = self.token_var.get().strip()
        c = self.channel_var.get().strip()
        if not t or not c.isdigit():
            messagebox.showerror("ข้อผิดพลาด", "กรุณากรอก Token และ Channel ID (ตัวเลข) ให้ถูกต้อง")
            return
        
        save_config(t, int(c))
        self.log("💾 บันทึกการตั้งค่าใหม่แล้ว กำลังรีเซ็ตบอท...")
        messagebox.showinfo("สำเร็จ", "บันทึกข้อมูลและกำลังอัปเดตการทำงานของบอททันที!")

        # สั่งหยุดบอทตัวเก่าแล้วเชื่อมต่อใหม่ทันทีในเบื้องหลัง
        if self.bot and self.loop:
            asyncio.run_coroutine_threadsafe(self.bot.close(), self.loop)
        
        # หน่วงเวลาเล็กน้อยแล้วสั่งเริ่มบอทใหม่ด้วยค่าใหม่
        self.root.after(1500, self.restart_bot_thread)

    def start_bot_thread(self):
        self.bot_thread = threading.Thread(target=self.run_discord_bot, daemon=True)
        self.bot_thread.start()

    def restart_bot_thread(self):
        if not self.bot_thread or not self.bot_thread.is_alive():
            self.start_bot_thread()
        else:
            self.log("🔄 บอทกำลังเชื่อมต่อใหม่ด้วย Token/Channel ID ใหม่...")

    def run_discord_bot(self):
        TOKEN, CHANNEL_ID = load_config()
        if not TOKEN or not CHANNEL_ID:
            self.log("❌ ยังไม่ได้ตั้งค่า Bot Token หรือ Channel ID")
            return

        intents = discord.Intents.default()
        intents.message_content = True
        self.bot = commands.Bot(command_prefix="!", intents=intents)
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)

        @self.bot.event
        async def on_ready():
            self.log(f"🟢 บอทออนไลน์สำเร็จ: {self.bot.user}")
            channel = self.bot.get_channel(CHANNEL_ID)
            if channel:
                embed = discord.Embed(
                    title="🖥️ ระบบควบคุมคอมพิวเตอร์ระยะไกล",
                    description="กดปุ่มด้านล่างเพื่อสั่ง Shutdown หรือ Restart เครื่องนี้ได้ทันที",
                    color=discord.Color.green()
                )
                await channel.send(embed=embed, view=ControlView(self))
                self.log(f"ส่งปุ่มควบคุมไปที่ห้อง ID: {CHANNEL_ID} แล้ว")
            else:
                self.log("❌ ไม่พบ Channel ID ที่ระบุ")

        @self.bot.command(name="shutdown")
        async def cmd_shutdown(ctx):
            if ctx.channel.id == CHANNEL_ID:
                await ctx.send("⚠️ กำลังสั่งปิดคอมพิวเตอร์...")
                self.log("ได้รับคำสั่ง !shutdown ผ่านแชท")
                trigger_shutdown()

        @self.bot.command(name="restart")
        async def cmd_restart(ctx):
            if ctx.channel.id == CHANNEL_ID:
                await ctx.send("🔄 กำลังสั่งรีสตาร์ทคอมพิวเตอร์...")
                self.log("ได้รับคำสั่ง !restart ผ่านแชท")
                trigger_restart()

        try:
            self.loop.run_until_complete(self.bot.start(TOKEN))
        except Exception as e:
            self.log(f"❌ เกิดข้อผิดพลาดกับบอท: {e}")

    # --- ระบบ System Tray ---
    def hide_window(self):
        self.root.withdraw()
        if not self.tray_icon:
            image = Image.new('RGB', (64, 64), color=(73, 109, 137))
            d = ImageDraw.Draw(image)
            d.rectangle([16, 16, 48, 48], fill=(255, 255, 255))

            menu = pystray.Menu(
                pystray.MenuItem('เปิดหน้าต่างตั้งค่า', self.show_window),
                pystray.MenuItem('ปิดโปรแกรม', self.exit_app)
            )
            self.tray_icon = pystray.Icon("PC Control Bot", image, "Discord PC Control", menu)
            threading.Thread(target=self.tray_icon.run, daemon=True).start()

    def show_window(self, icon=None, item=None):
        if self.tray_icon:
            self.tray_icon.stop()
            self.tray_icon = None
        self.root.after(0, self.root.deiconify)

    def exit_app(self, icon=None, item=None):
        if self.tray_icon:
            self.tray_icon.stop()
        os._exit(0)

if __name__ == "__main__":
    root = tk.Tk()
    app = BotApp(root)
    root.mainloop()