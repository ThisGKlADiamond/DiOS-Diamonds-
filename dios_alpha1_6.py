#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DiOS alpha 1.6
A text-mode "operating system" simulator written in Python.

Run:  python dios_alpha1_6.py
"""
import ast
import calendar
import getpass
import hashlib
import hmac
import json
import math
import operator
import os
import random
import re
import secrets
import shlex
import shutil
import sys
import time
import zipfile
from contextlib import contextmanager
from datetime import datetime

# ----------------------------------------------------------------------------
# Optional platform features
# ----------------------------------------------------------------------------
if os.name == "nt":
    os.system("")  # enables ANSI colours in the Windows console

# Tab completion and history (Unix/Linux and some consoles)
COMMANDS = []  # filled in by DiOS.__init__
HAS_READLINE = False
try:
    import readline

    def _completer(text, state):
        options = [c for c in COMMANDS if c.startswith(text)]
        return options[state] if state < len(options) else None

    readline.set_completer(_completer)
    if readline.__doc__ and "libedit" in readline.__doc__:
        readline.parse_and_bind("bind ^I rl_complete")
    else:
        readline.parse_and_bind("tab: complete")
    HAS_READLINE = True
except ImportError:
    pass

# Sound and system keys (Windows)
try:
    import winsound
    import msvcrt

    HAS_WINDOWS_API = True
except ImportError:
    HAS_WINDOWS_API = False

# ----------------------------------------------------------------------------
# Constants
# ----------------------------------------------------------------------------
VERSION = "alpha 1.6"
try:
    SCRIPT_PATH = os.path.abspath(__file__)
except NameError:
    SCRIPT_PATH = ""
BASE_DIR = os.path.dirname(SCRIPT_PATH) if SCRIPT_PATH else os.getcwd()
CONFIG_FILE = os.path.join(BASE_DIR, "dios_sys.json")
BACKUP_FILE = os.path.join(BASE_DIR, "dios_sys_backup.json")

RESET = "\033[0m"
ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

THEMES = {
    "standard": "\033[37m",
    "matrix": "\033[32m",
    "cyber": "\033[36m",
    "warning": "\033[31m",
    "hacker": "\033[1;32m",
    "neon": "\033[1;35m",
    "med_cyan": "\033[1;36m",
    "med_white": "\033[1;37m",
    "med_red": "\033[1;31m",
    "dark": "\033[30m",
    "edu_gold": "\033[33m",
    "gold": "\033[1;33m",
    "retro": "\033[1;34m",
}

# Wallpapers are mapped to ANSI backgrounds
WALLPAPERS = {
    "black": "\033[40m",
    "blue": "\033[44m",
    "magenta": "\033[45m",
    "purple": "\033[45m",
    "cyan": "\033[46m",
    "white": "\033[47m",
    "green": "\033[42m",
    "flowers": "\033[42m",
    "rain": "\033[44m",
    "gold_grid": "\033[43m",
    "retro_grid": "\033[44m",
}

DEFAULT_THEMES = ["cyber", "neon", "matrix", "hacker", "standard", "dark"]
THEME_SHOP = {"1": ("Gold Theme", "gold", 150), "2": ("Retro Theme", "retro", 75)}

# Economy
STARTER_COINS = 62
BANK_DEPOSIT_RATE = 0.05   # per interest tick
BANK_LOAN_RATE = 0.03      # per interest tick
BANK_LOAN_LIMIT = 200
BANK_TICK_COMMANDS = 10    # one interest tick every N typed commands
HINT_TICKET_PRICE = 15
REWARD_CODES = {"777": 100}

RESERVED_NAMES = {"root", "new", "guest", "shutdown"}

DEFAULT_PROCESSES = {1: "dios_kernel", 102: "vfs_daemon", 105: "net_listener", 214: "sysmon_bg"}
PID_VFS, PID_NET = 102, 105

FAKE_SERVERS = {
    "admin@192.168.0.100": {
        "password": "admin",
        "files": {
            "logs.asc": "   \\_/\n  (o.o)\n   > ^ <\nASCII Server Cat!",
            "secret.txt": "Project Moryak was abandoned. Reward code for 100 coins: 777",
            "readme.txt": "Welcome to the DiOS test server.\nCommands: ls, cat <file>, get <file>, exit",
        },
    }
}

WEB_PAGES = {
    "dios.net": ["=== DiOS Network - Home ===",
                 "Welcome to the DiOS web!",
                 "Sites: news.dios.net | wiki.dios.net | store.dios.net"],
    "wiki.dios.net": ["=== DiOS Wiki ===",
                      "DiOS is a text-mode operating system written in Python.",
                      "Rumour has it that a few commands are not listed in 'help'.",
                      "Can you find them all?"],
    "store.dios.net": ["=== DIAM Store (web) ===",
                       "Use the 'store' command on your desktop to buy apps, hint tickets and themes."],
}
NEWS_HEADLINES = [
    "DiOS alpha 1.6 released: the whole system now speaks English!",
    "Scientists confirm: the Diamond Coin is the most stable virtual currency.",
    "Local student earns Academic Genius title in record time.",
    "Bank interest rates remain unchanged for the 10th command in a row.",
    "Spam filters improve: 'Buy cheap RAM' emails are on the decline.",
    "Project Moryak: what really happened? Experts are divided.",
]

CHAT_REPLIES = {
    "Alex (Friend)": ["Hey! How's your day going?", "Haha, nice one!",
                      "Want to play number_guess later?",
                      "I earned some coins in Education OS today, you should try it!",
                      "Cool. Talk to you later!"],
}
AI_RULES = [
    (("hello", "hi", "hey"), "Hello! I am CodeMind AI. Ask me about DiOS."),
    (("help", "command"), "Type 'help' or 'full_help' in the terminal to see every command."),
    (("coin", "money", "earn"), "Earn coins in Education OS, in games, by reading your mail, or with the bank."),
    (("bank", "loan", "deposit"), "Deposits earn interest every 10 commands. Loans cost interest too, so repay them!"),
    (("joke",), "Why do programmers prefer dark mode? Because light attracts bugs."),
    (("bye", "exit"), "Goodbye! Come back soon."),
]
AI_FALLBACK = ["Interesting! Tell me more.", "I am still learning. Could you rephrase that?",
               "Processing... Have you tried turning it off and on again?"]

# ----------------------------------------------------------------------------
# Command documentation (single source for help / full_help)
# ----------------------------------------------------------------------------
HELP_GROUPS = [
    ("System", ["menu", "help", "full_help", "clear", "version", "changelog", "update", "sysmon", "time",
                "calendar", "weather", "charge", "notifications", "history", "lock", "restart", "shutdown",
                "exit"]),
    ("Accounts", ["whoami", "users", "new_user", "su", "sudo", "passwd", "profile", "coins", "bank", "redeem"]),
    ("Files", ["files", "ls", "pwd", "cd", "mkdir", "touch", "cp", "mv", "rm", "cat", "edit", "zip", "unzip",
               "backup", "restore"]),
    ("Shell", ["echo", "alias", "unalias", "autostart", "sh", "run", "ps", "kill"]),
    ("Network", ["ping", "wget", "ssh", "browser"]),
    ("Apps", ["notepad", "paint", "calc", "mail", "messages", "antivirus", "settings", "store", "resolution"]),
    ("Games", ["construction", "number_guess", "moryak.exe"]),
]

COMMAND_DOCS = {
    "menu": "Show the main menu",
    "help": "Show the short command list",
    "full_help": "Show every command with a description",
    "clear": "Clear the desktop output",
    "version": "Show version information",
    "changelog": "Show what is new in this version",
    "update": "Check for system updates",
    "sysmon": "Live CPU / RAM / battery monitor",
    "time": "Show the date, time and uptime",
    "calendar": "Show a calendar: calendar [month] [year]",
    "weather": "Show the local weather",
    "charge": "Charge the battery to 100%",
    "notifications": "Notification center: notifications [clear]",
    "history": "Command history: history [clear]  (repeat with !! or !N)",
    "lock": "Lock the screen",
    "restart": "Restart DiOS",
    "shutdown": "Power off the computer",
    "exit": "Log out",
    "whoami": "Show the current user",
    "users": "List all accounts",
    "new_user": "Create a new account",
    "su": "Switch user: su [user]",
    "sudo": "Run a command as administrator: sudo <command>",
    "passwd": "Change a password: passwd [user]",
    "profile": "Show your level, XP and title",
    "coins": "Show your Diamond Coins balance",
    "bank": "Bank: bank [status | deposit N | withdraw N | loan N | repay N | transfer USER N]",
    "redeem": "Redeem a reward code: redeem <code>",
    "files": "File explorer: files [dir]",
    "ls": "List a directory: ls [-l] [dir]",
    "pwd": "Print the current directory",
    "cd": "Change directory: cd [dir]  (cd - goes back)",
    "mkdir": "Create a directory: mkdir [-p] <dir>",
    "touch": "Create an empty file: touch <file>",
    "cp": "Copy: cp [-f] <src> <dest>",
    "mv": "Move or rename: mv [-f] <src> <dest>",
    "rm": "Delete: rm [-rf] <file_or_dir> ...",
    "cat": "Print a file: cat <file>",
    "edit": "Line editor: edit <file>",
    "zip": "Create a real ZIP archive: zip <file_or_dir> [archive.zip]",
    "unzip": "Extract a ZIP archive: unzip <file.zip> [dest_dir]",
    "backup": "Back up the system data",
    "restore": "Restore the system data from the backup",
    "echo": "Print text or write it to a file: echo <text> [> file | >> file]",
    "alias": "Create a shortcut: alias name=command",
    "unalias": "Remove a shortcut: unalias <name>",
    "autostart": "Command that runs at login: autostart <command> | autostart clear",
    "sh": "Run a script: sh <file.dsh>",
    "run": "Run a script (adds .dsh): run <name>",
    "ps": "List running processes",
    "kill": "Stop a process: kill <pid>  (system services need sudo)",
    "ping": "Ping a host: ping <host>",
    "wget": "Download a file: wget <url>",
    "ssh": "Remote terminal: ssh <user@ip>",
    "browser": "Open the web browser",
    "notepad": "Open the notepad",
    "paint": "ASCII paint",
    "calc": "Scientific calculator",
    "mail": "Mail client",
    "messages": "Messenger",
    "antivirus": "Scan the system and clean spam",
    "settings": "System settings",
    "store": "DIAM Store (apps, items and themes)",
    "resolution": "Display manager",
    "construction": "City builder game (install from the Store)",
    "number_guess": "Number guessing game (install from the Store)",
    "moryak.exe": "Project Moryak: reboot into Education OS",
}

CHANGELOG = [
    "DiOS alpha 1.6 - what is new",
    "",
    "NEW",
    "  * The whole system is now in English (menus, apps, messages).",
    "  * New commands: ls, pwd, touch, cp, mv, echo, users, passwd, version, changelog,",
    "    redeem, unalias, full_help. 'history' supports !! and !N.",
    "  * Real ZIP support: zip / unzip now create and extract real archives.",
    "  * Passwords are stored as salted hashes and are hidden while typing.",
    "  * Bank: status and transfer sub-commands, transfers send a mail to the receiver.",
    "  * Hint Tickets now work in Education OS (type 'hint' during a question).",
    "  * Services matter: killing net_listener breaks the network, vfs_daemon breaks files.",
    "  * Line editor: edit / delete / insert lines. Paged output for long text.",
    "  * Antivirus removes spam mail, browser has a few pages, messenger has real chats.",
    "  * Battery in the taskbar, unread mail counter, system log in the admin panel.",
    "  * More questions in every Education OS subject, Spanish and German added.",
    "",
    "FIXED",
    "  * Logging in no longer loops back to the login screen.",
    "  * BIOS crashed with a KeyError - fixed.",
    "  * 'bank deposit/withdraw/loan/repay' were unreachable - fixed.",
    "  * 'hide_seek' crashed the shell - removed completely.",
    "  * 'update' used to downgrade the system - fixed.",
    "  * Coins and XP earned in Education / Medicine OS were lost on exit - now saved.",
    "  * 'restore' was undone by the next save - fixed.",
    "  * Data file is now stored next to the OS, not in the current folder.",
    "  * 'autostart clear', 'full_help' and the '777' reward code now work.",
    "  * Lab recipes with Na and Cl never matched - fixed.",
    "  * Russian vocabulary test asked for the wrong language - rewritten.",
    "  * wget/paint/edit/cat can no longer touch system files without sudo.",
    "  * Bank interest no longer ticks twice for sudo / script commands.",
    "  * Calculator uses a safe expression parser instead of eval().",
    "  * Crashes inside a command no longer kill the whole system.",
]


# ----------------------------------------------------------------------------
# Helper functions
# ----------------------------------------------------------------------------
def parse_version(text):
    return tuple(int(n) for n in re.findall(r"\d+", text))


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(8)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()
    return f"{salt}${digest}"


def check_password(password, stored):
    try:
        salt, digest = stored.split("$", 1)
    except (ValueError, AttributeError):
        return False
    candidate = hash_password(password, salt).split("$", 1)[1]
    return hmac.compare_digest(candidate, digest)


def visible_len(text):
    return len(ANSI_RE.sub("", text))


def wrap_ansi(text, width):
    """Split text into lines of at most `width` visible characters, keeping colours."""
    text = text.replace("\t", "    ")
    width = max(1, width)
    if visible_len(text) <= width:
        return [text]
    lines, current, count, active = [], "", 0, ""
    for token in re.split(r"(\x1b\[[0-9;]*[A-Za-z])", text):
        if not token:
            continue
        if ANSI_RE.fullmatch(token):
            current += token
            if token.endswith("m"):
                active = "" if token in ("\033[0m", "\033[m") else active + token
            continue
        for ch in token:
            if count >= width:
                lines.append(current)
                current, count = active, 0
            current += ch
            count += 1
    lines.append(current)
    return lines


def norm_answer(text):
    return re.sub(r"[\s.,!?]+", "", str(text).lower())


def answer_matches(answer, accepted):
    return norm_answer(answer) in {norm_answer(a) for a in accepted}


def colour_numbers(code):
    nums = [int(n) for n in re.findall(r"\d+", code)]
    return nums


def low_contrast(fg_code, bg_code):
    """True when plain (non-bold) text colour equals the background colour."""
    fg_nums, bg_nums = colour_numbers(fg_code), colour_numbers(bg_code)
    if 1 in fg_nums:
        return False
    fg = [n for n in fg_nums if 30 <= n <= 37]
    bg = [n for n in bg_nums if 40 <= n <= 47]
    return bool(fg and bg and fg[0] - 30 == bg[0] - 40)


# --- safe calculator -------------------------------------------------------
_BIN_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
            ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow}
_CALC_FUNCS = {name: fn for name, fn in vars(math).items() if callable(fn) and not name.startswith("_")}
_CALC_FUNCS.update({"abs": abs, "round": round, "min": min, "max": max})
_CALC_CONSTS = {"pi": math.pi, "e": math.e, "tau": math.tau, "inf": math.inf}
_HEAVY_FUNCS = {"factorial", "comb", "perm"}


def safe_eval(expression, names=None):
    """Evaluate a numeric expression without using eval()."""
    names = names or {}
    tree = ast.parse(expression.strip(), mode="eval")

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant):
            if type(node.value) in (int, float, complex):
                return node.value
            raise ValueError("only numbers are allowed")
        if isinstance(node, ast.BinOp):
            op = _BIN_OPS.get(type(node.op))
            if op is None:
                raise ValueError("operator not allowed")
            left, right = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Pow):
                if abs(right) > 5000:
                    raise ValueError("exponent too large")
                if isinstance(left, int) and isinstance(right, int) and right > 0 \
                        and left.bit_length() * right > 200000:
                    raise ValueError("result too large")
            return op(left, right)
        if isinstance(node, ast.UnaryOp):
            if isinstance(node.op, ast.USub):
                return -ev(node.operand)
            if isinstance(node.op, ast.UAdd):
                return +ev(node.operand)
            raise ValueError("operator not allowed")
        if isinstance(node, ast.Name):
            if node.id in names:
                return names[node.id]
            if node.id in _CALC_CONSTS:
                return _CALC_CONSTS[node.id]
            raise ValueError(f"unknown name '{node.id}'")
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.keywords:
                raise ValueError("unsupported function call")
            fn = _CALC_FUNCS.get(node.func.id)
            if fn is None:
                raise ValueError(f"unknown function '{node.func.id}'")
            args = [ev(a) for a in node.args]
            if node.func.id in _HEAVY_FUNCS and any(isinstance(a, (int, float)) and abs(a) > 5000 for a in args):
                raise ValueError("argument too large")
            return fn(*args)
        raise ValueError("unsupported expression")

    return ev(tree)


def split_command(text):
    """shlex.split that also copes with Windows paths (backslashes)."""
    if os.name == "nt":
        parts = shlex.split(text, posix=False)
        return [p[1:-1] if len(p) >= 2 and p[0] == p[-1] and p[0] in "\"'" else p for p in parts]
    return shlex.split(text)


# ----------------------------------------------------------------------------
# Education OS question banks  (question, [accepted answers])
# ----------------------------------------------------------------------------
ENGLISH_TASKS = [
    ("Correct the grammar: 'He don't like apples.'", ["he doesn't like apples", "he does not like apples"]),
    ("What is the past tense of 'go'?", ["went"]),
    ("What is the plural of 'child'?", ["children"]),
    ("Choose the correct word: 'They ___ going to school.' (is/are)", ["are"]),
    ("What is the opposite of 'ancient'?", ["modern", "new"]),
    ("Fill in: 'I have ___ apple.' (a/an)", ["an"]),
]
PHYSICS_TASKS = [
    ("What is the formula for force? (F = ?)", ["m*a", "ma", "m a"]),
    ("What is the SI unit of force?", ["newton", "newtons", "n"]),
    ("What is the unit of electrical resistance?", ["ohm", "ohms"]),
    ("What is the freezing point of water in degrees Celsius?", ["0", "0c", "0°c"]),
    ("Which planet has the strongest gravity in our solar system?", ["jupiter"]),
    ("Approximate speed of light in km/s? (300000)", ["300000", "299792", "299792.458"]),
]
CHEMISTRY_TASKS = [
    ("What is the chemical symbol for Gold?", ["au"]),
    ("What is the chemical formula of water?", ["h2o"]),
    ("What is the symbol for Sodium?", ["na"]),
    ("What is the pH of pure water?", ["7"]),
    ("What is the most abundant gas in Earth's atmosphere?", ["nitrogen", "n2"]),
    ("What is the symbol for Iron?", ["fe"]),
]
HISTORY_TASKS = [
    ("In what year did World War II end?", ["1945"]),
    ("Who was the first President of the United States?", ["george washington", "washington"]),
    ("In what year did the Berlin Wall fall?", ["1989"]),
    ("Which ancient civilization built the pyramids of Giza?", ["egyptians", "ancient egyptians", "egyptian", "egypt"]),
    ("In what year did Columbus first reach the Americas?", ["1492"]),
    ("Who was the first person to walk on the Moon?", ["neil armstrong", "armstrong"]),
]
BIOLOGY_TASKS = [
    ("What is the powerhouse of the cell?", ["mitochondria", "mitochondrion"]),
    ("Which molecule carries genetic information?", ["dna"]),
    ("How many chambers does the human heart have?", ["4", "four"]),
    ("What process do plants use to make food from sunlight?", ["photosynthesis"]),
    ("What is the largest organ of the human body?", ["skin"]),
    ("Which blood cells carry oxygen?", ["red blood cells", "red blood cell", "erythrocytes", "red cells"]),
]
GEOGRAPHY_TASKS = [
    ("What is the capital of Australia?", ["canberra"]),
    ("What is the longest river in Africa?", ["nile", "the nile"]),
    ("What is the largest ocean on Earth?", ["pacific", "pacific ocean", "the pacific ocean"]),
    ("On which continent is the Sahara Desert?", ["africa"]),
    ("What is the capital of Canada?", ["ottawa"]),
    ("What is the tallest mountain above sea level?", ["everest", "mount everest", "mt everest"]),
]
SOCIAL_TASKS = [
    ("What is the basic unit of society?", ["family"]),
    ("What do we call animals that eat only plants?", ["herbivores", "herbivore"]),
    ("What is the layer of gases around the Earth called?", ["atmosphere"]),
    ("Which season comes after winter?", ["spring"]),
    ("What do we call energy that comes from the sun?", ["solar", "solar energy", "solar power"]),
    ("How many days are in a leap year?", ["366"]),
]
INFORMATICS_TASKS = [
    ("What does RAM stand for?", ["random access memory"]),
    ("What does CPU stand for?", ["central processing unit"]),
    ("How many bits are in a byte?", ["8", "eight"]),
    ("What does HTML stand for?", ["hypertext markup language", "hyper text markup language"]),
    ("Which number system uses only 0 and 1?", ["binary"]),
    ("What does OS stand for?", ["operating system"]),
]
LOGIC_TASKS = [
    ("What will this code print: print(2 + 2 * 2)?", ["6"]),
    ("Fix the error: whil True: print('A')", ["while true: print('a')", "while true:"]),
    ("Logic: if A > B and B > C, is A > C? (yes/no)", ["yes"]),
    ("What data type is the number 3.14 in Python?", ["float"]),
    ("What does len('DiOS') return?", ["4"]),
    ("How many times does 'for i in range(3):' repeat its body?", ["3", "three"]),
    ("What does 'not True' evaluate to in Python?", ["false"]),
]
EDU_SUBJECTS = {
    "1": ("English", ENGLISH_TASKS), "3": ("Physics", PHYSICS_TASKS), "4": ("Chemistry", CHEMISTRY_TASKS),
    "5": ("History", HISTORY_TASKS), "6": ("Biology", BIOLOGY_TASKS), "7": ("Geography", GEOGRAPHY_TASKS),
    "8": ("Social Studies / Nature", SOCIAL_TASKS), "9": ("Informatics", INFORMATICS_TASKS),
}
ALL_TASKS = [t for _, tasks in EDU_SUBJECTS.values() for t in tasks] + LOGIC_TASKS

# English -> [accepted translations]; the first one is shown as the correct answer
FOREIGN_WORDS = {
    "French": [("Hello", ["bonjour"]), ("School", ["école", "ecole"]), ("Dog", ["chien"]),
               ("Thank you", ["merci"]), ("Cat", ["chat"]), ("Book", ["livre"]), ("Apple", ["pomme"])],
    "Italian": [("Hello", ["ciao"]), ("School", ["scuola"]), ("Cat", ["gatto"]), ("Book", ["libro"]),
                ("Dog", ["cane"]), ("Apple", ["mela"]), ("Thank you", ["grazie"])],
    "Spanish": [("Hello", ["hola"]), ("School", ["escuela"]), ("Cat", ["gato"]), ("Book", ["libro"]),
                ("Dog", ["perro"]), ("Apple", ["manzana"]), ("Thank you", ["gracias"])],
    "German": [("Hello", ["hallo"]), ("School", ["schule"]), ("Cat", ["katze"]), ("Book", ["buch"]),
               ("Dog", ["hund"]), ("Apple", ["apfel"]), ("Thank you", ["danke"])],
    "Russian": [("Hello", ["привет", "privet"]), ("School", ["школа", "shkola"]),
                ("Cat", ["кошка", "koshka"]), ("Book", ["книга", "kniga"]),
                ("Apple", ["яблоко", "yabloko"]), ("Thank you", ["спасибо", "spasibo"]),
                ("Dog", ["собака", "sobaka"])],
}
SCRAMBLE_WORDS = ["algorithm", "biology", "terminal", "computer", "keyboard", "network", "diamond",
                  "database", "software", "internet"]

LAB_ELEMENTS = {"H": "Hydrogen", "O": "Oxygen", "Na": "Sodium", "Cl": "Chlorine", "C": "Carbon"}
# sorted tuple of elements -> (name, coins, D-MED inventory key or None)
LAB_RECIPES = {
    ("H", "H", "O"): ("Water (H2O)", 20, None),
    ("Cl", "Na"): ("Salt (NaCl)", 15, None),
    ("C", "O", "O"): ("Carbon Dioxide (CO2)", 25, None),
    ("H", "H"): ("Hydrogen gas (H2)", 10, None),
    ("Cl", "H"): ("Hydrochloric Acid (HCl)", 30, None),
    # Pharma-bridge: these go straight into the D-MED pharmacy
    ("C", "H", "O"): ("Paracetamol formula", 35, "Paracetamol"),
    ("C", "Cl", "H"): ("Advanced Antibiotics compound", 50, "Antibiotics"),
    ("Cl", "Na", "O"): ("Sterile Antiseptic solution", 40, "Antiseptic"),
}
LAB_RECIPES = {tuple(sorted(k)): v for k, v in LAB_RECIPES.items()}

MED_CASES = [
    ("High fever, cough, loss of taste", ["covid", "covid-19"]),
    ("Headache, stiff neck, light sensitivity", ["meningitis"]),
    ("Chest pain, shortness of breath, left arm pain", ["heart attack", "myocardial infarction"]),
    ("Frequent urination, excessive thirst, fatigue", ["diabetes"]),
    ("Itchy eyes, sneezing, runny nose in spring", ["allergy", "allergies", "hay fever"]),
    ("Fever, sore throat, swollen tonsils", ["tonsillitis", "strep throat"]),
]
MED_CATALOG = {"1": ("Paracetamol (Pain/Fever)", 10, "Paracetamol"),
               "2": ("Antibiotics (Infection)", 25, "Antibiotics"),
               "3": ("Adrenaline (Emergency)", 50, "Adrenaline")}


class DiOS:
    def __init__(self):
        self.version = VERSION
        self.config_file = CONFIG_FILE
        self.backup_file = BACKUP_FILE
        self.current_dir = os.getcwd()
        self.previous_dir = self.current_dir
        self.current_user = "Guest"
        self.user_data = {}
        self.users_db = {}
        self.root_hash = hash_password("root")
        self.root_record = None
        self.syslog = []
        self.saved_version = None
        self.screen_buffer = []
        self.command_history = []
        self.battery = 100
        self._battery_warned = set()
        self.boot_time = time.time()
        self.processes = dict(DEFAULT_PROCESSES)
        self.fake_servers = FAKE_SERVERS
        self.power_on = True
        self.current_state = "boot"
        self.active_app = None
        self.notification = None
        self.theme_prefix = THEMES["cyber"]
        self.script_depth = 0

        self.commands = {
            "menu": lambda p, s: self.show_menu(),
            "help": lambda p, s: self.show_help(),
            "full_help": lambda p, s: self.show_full_help(),
            "clear": lambda p, s: self.screen_buffer.clear(),
            "version": self.cmd_version,
            "changelog": lambda p, s: self._output(CHANGELOG),
            "update": lambda p, s: self.run_update(),
            "sysmon": lambda p, s: self.run_sysmon(),
            "time": self.cmd_time,
            "calendar": self.run_calendar,
            "weather": lambda p, s: self.run_weather(),
            "charge": self.cmd_charge,
            "notifications": self.cmd_notifications,
            "history": self.cmd_history,
            "lock": lambda p, s: self.lock_screen(),
            "restart": self.cmd_restart,
            "shutdown": self.cmd_shutdown,
            "exit": self.cmd_exit,
            "whoami": lambda p, s: self._print_buf(self.current_user),
            "users": self.cmd_users,
            "new_user": lambda p, s: self.create_new_user(),
            "su": self.cmd_su,
            "sudo": self.cmd_sudo,
            "passwd": self.cmd_passwd,
            "profile": lambda p, s: self.run_profile(),
            "coins": lambda p, s: self._print_buf(f"Diamond Coins: {self.user_data.get('coins', 0)}"),
            "bank": lambda p, s: self.run_bank(p),
            "redeem": self.cmd_redeem,
            "files": self.cmd_files,
            "ls": self.cmd_ls,
            "pwd": lambda p, s: self._print_buf(os.getcwd()),
            "cd": self.cmd_cd,
            "mkdir": self.cmd_mkdir,
            "touch": self.cmd_touch,
            "cp": self.cmd_cp,
            "mv": self.cmd_mv,
            "rm": self.cmd_rm,
            "cat": self.cmd_cat,
            "edit": self.cmd_edit,
            "zip": self.cmd_zip,
            "unzip": self.cmd_unzip,
            "backup": lambda p, s: self.backup_system(),
            "restore": lambda p, s: self.restore_system(),
            "echo": self.cmd_echo,
            "alias": self.cmd_alias,
            "unalias": self.cmd_unalias,
            "autostart": self.cmd_autostart,
            "sh": self.cmd_script,
            "run": self.cmd_script,
            "ps": lambda p, s: self.run_ps(),
            "kill": self.cmd_kill,
            "ping": lambda p, s: self.run_ping(p[1] if len(p) > 1 else "127.0.0.1"),
            "wget": self.cmd_wget,
            "ssh": self.cmd_ssh,
            "browser": lambda p, s: self.run_browser(),
            "notepad": lambda p, s: self.run_notepad(),
            "paint": lambda p, s: self.run_paint(s),
            "calc": lambda p, s: self.run_calculator(),
            "mail": lambda p, s: self.run_mail(),
            "messages": lambda p, s: self.run_messages(),
            "antivirus": lambda p, s: self.run_antivirus(),
            "settings": lambda p, s: self.run_settings(),
            "store": lambda p, s: self.run_store(),
            "resolution": lambda p, s: self.run_resolution(),
            "construction": lambda p, s: self.run_construction_sim(),
            "number_guess": lambda p, s: self.play_number_guess(),
            "moryak.exe": self.cmd_moryak,
            "1191": self.cmd_admin,  # hidden: root admin panel
        }
        COMMANDS[:] = sorted(c for c in self.commands if c != "1191")
        self._migrate_legacy_config()

    # ------------------------------------------------------------------
    # Output helpers
    # ------------------------------------------------------------------
    def _rl(self, text):
        """Mark ANSI codes as zero-width for readline so long lines wrap correctly."""
        if HAS_READLINE:
            return ANSI_RE.sub(lambda m: "\001" + m.group(0) + "\002", text)
        return text

    def _read_password(self, prompt="Password: "):
        try:
            if sys.stdin.isatty():
                return getpass.getpass(prompt)
        except Exception:
            pass
        return input(prompt)

    def _print_buf(self, text):
        for line in str(text).split("\n"):
            self.screen_buffer.append(f"{self.theme_prefix}{line}")
        if len(self.screen_buffer) > 500:
            del self.screen_buffer[:-500]

    def _say(self, text):
        """Print to the desktop buffer, or directly when inside Education / Medicine OS."""
        if self.current_state in ("edu_os", "med_os"):
            print(text)
        else:
            self._print_buf(text)

    def _print_unknown(self, cmd=""):
        if cmd:
            self._print_buf(f"Unknown command: {cmd}")
        self._print_buf("Type 'help' to see the list of available commands.")
        self.beep(400, 250)

    def _clear_screen(self):
        os.system("cls" if os.name == "nt" else "clear")

    def _screen_size(self):
        if self.user_data.get("dynamic_resolution", True):
            cols, lines = shutil.get_terminal_size(fallback=(80, 60))
            return max(50, cols), max(15, lines)
        return 80, 60

    def _avail_rows(self):
        return max(5, self._screen_size()[1] - 8)

    def _output(self, lines):
        """Show lines on the desktop, or in a pager when they do not fit."""
        lines = list(lines)
        if len(lines) <= self._avail_rows():
            for line in lines:
                self._print_buf(line)
            return
        self._clear_screen()
        rows = max(5, shutil.get_terminal_size(fallback=(80, 24)).lines - 2)
        i = 0
        while i < len(lines):
            for line in lines[i:i + rows]:
                print(f"{self.theme_prefix}{line}{RESET}")
            i += rows
            if i < len(lines):
                if input(f"-- More ({min(i, len(lines))}/{len(lines)}) [Enter = next, q = quit] -- ") \
                        .strip().lower() == "q":
                    break
        input("-- End. Press Enter to return --")

    def _box(self, title, rows, color=None):
        color = color or THEMES["cyber"]
        inner = max([len(title)] + [len(r) for r in rows]) + 2
        out = [f"{color}╔{'═' * inner}╗", f"║ {title.ljust(inner - 1)}║", f"╠{'═' * inner}╣"]
        out += [f"║ {r.ljust(inner - 1)}║" for r in rows]
        out.append(f"╚{'═' * inner}╝{THEMES['standard']}")
        return out

    @contextmanager
    def _app(self, name):
        self.active_app = name
        try:
            yield
        finally:
            self.active_app = None

    def beep(self, freq=600, duration=150):
        if not self.user_data.get("sound", True):
            return
        if HAS_WINDOWS_API:
            try:
                winsound.Beep(freq, duration)
            except Exception:
                pass
        else:
            sys.stdout.write("\a")
            sys.stdout.flush()

    def set_4_3_resolution(self):
        sys.stdout.write("\x1b[8;60;80t")
        sys.stdout.flush()

    def set_notify(self, text):
        self.notification = (text, time.time())
        stamp = datetime.now().strftime("%H:%M:%S")
        notes = self.user_data.setdefault("notifications", [])
        notes.insert(0, f"[{stamp}] {text}")
        del notes[50:]
        self.beep(800, 100)

    def _log(self, text):
        self.syslog.append(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {text}")
        del self.syslog[:-100]

    # ------------------------------------------------------------------
    # XP / coins
    # ------------------------------------------------------------------
    def add_xp(self, amount):
        data = self.user_data
        if data.get("xp_boost", False):
            amount *= 2
        data["xp"] = data.get("xp", 0) + amount
        data.setdefault("level", 1)
        self._say(f"{THEMES['edu_gold']}✨ +{amount} XP!{THEMES['standard']}")
        leveled = False
        while data["xp"] >= data["level"] * 100:
            data["xp"] -= data["level"] * 100
            data["level"] += 1
            leveled = True
        if leveled:
            self.update_title()
            self.set_notify(f"🎉 LEVEL UP! You are now Level {data['level']}")
            self._say(f"{THEMES['gold']}🎉 LEVEL UP! You are now Level {data['level']} ({data['title']}){THEMES['standard']}")
            self.beep(1200, 300)

    def update_title(self):
        lvl = self.user_data.setdefault("level", 1)
        if lvl >= 20:
            title = "Academic Genius"
        elif lvl >= 15:
            title = "Master Scholar"
        elif lvl >= 10:
            title = "Senior Student"
        elif lvl >= 5:
            title = "Dedicated Learner"
        else:
            title = "Novice"
        self.user_data["title"] = title

    def earn(self, coins=0, xp=0):
        """Give coins / XP and save immediately so nothing is lost on exit."""
        if coins:
            self.user_data["coins"] = self.user_data.get("coins", 0) + coins
        if xp:
            self.add_xp(xp)
        self.save_system()

    # ------------------------------------------------------------------
    # Persistence & backups
    # ------------------------------------------------------------------
    def _migrate_legacy_config(self):
        """Older versions kept dios_sys.json in the current folder; adopt it once."""
        cwd = os.getcwd()
        for name, target in (("dios_sys.json", self.config_file), ("dios_sys_backup.json", self.backup_file)):
            legacy = os.path.join(cwd, name)
            if not os.path.exists(target) and os.path.exists(legacy) \
                    and os.path.realpath(legacy) != os.path.realpath(target):
                try:
                    shutil.copy(legacy, target)
                except OSError:
                    pass

    def _new_user_record(self, name, country, password, coins=0):
        record = {
            "name": name, "country": country, "password_hash": hash_password(password),
            "theme": "cyber", "wallpaper": "black", "taskbar_color": "neon",
            "installed_apps": [], "coins": coins, "level": 1, "xp": 0, "title": "Novice",
            "xp_boost": False, "hint_tickets": 0,
            "bank_deposit": 0, "bank_loan": 0, "bank_timer": 0,
            "aliases": {}, "autostart": "", "dynamic_resolution": True, "sound": True,
            "themes_owned": list(DEFAULT_THEMES), "notifications": [], "redeemed": [],
            "contacts": {"1": "Alex (Friend)", "2": "CodeMind AI"},
            "last_seen_version": self.version, "inbox": [],
        }
        self._send_mail(record, "DiOS Team", f"Welcome to {self.version}!",
                        "Welcome to DiOS!\nType 'full_help' to see every command.\n"
                        "Tips: use 'bank' to grow your coins, 'store' to buy apps and 'changelog' to see what is new.")
        return record

    def _migrate_user(self, data, name="user"):
        """Bring an account created by an older version up to date."""
        defaults = {
            "name": name, "country": "Unknown", "theme": "cyber", "wallpaper": "black",
            "taskbar_color": "neon", "installed_apps": [], "coins": 0, "level": 1, "xp": 0,
            "title": "Novice", "xp_boost": False, "hint_tickets": 0, "bank_deposit": 0,
            "bank_loan": 0, "bank_timer": 0, "aliases": {}, "autostart": "",
            "dynamic_resolution": True, "sound": True, "themes_owned": list(DEFAULT_THEMES),
            "notifications": [], "redeemed": [], "inbox": [],
            "contacts": {"1": "Alex (Friend)", "2": "CodeMind AI"},
        }
        for key, value in defaults.items():
            data.setdefault(key, value)
        if "password" in data:  # plaintext password from an old version
            data["password_hash"] = hash_password(str(data.pop("password")))
        data.pop("magic_door_bought", None)

    def _apply_saved(self, saved):
        if not isinstance(saved, dict):
            raise ValueError("bad config")
        if "users_db" not in saved:  # very old single-user format
            self.users_db = {saved.get("name", "Guest"): saved}
        else:
            self.users_db = saved["users_db"]
        if not isinstance(self.users_db, dict) or not self.users_db:
            raise ValueError("no users")
        self.saved_version = saved.get("version")
        if saved.get("root_hash"):
            self.root_hash = saved["root_hash"]
        self.syslog = list(saved.get("syslog", []))[-100:]
        for uname, record in self.users_db.items():
            self._migrate_user(record, uname)

    def save_system(self):
        if not self.users_db:
            return False
        try:
            if self.current_user in self.users_db:
                self.users_db[self.current_user] = self.user_data
            payload = {"version": self.version, "root_hash": self.root_hash,
                       "syslog": self.syslog, "users_db": self.users_db}
            tmp = self.config_file + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=4)
            os.replace(tmp, self.config_file)
            return True
        except (OSError, TypeError, ValueError):
            return False

    def load_system(self):
        if not os.path.exists(self.config_file):
            return False
        try:
            with open(self.config_file, "r", encoding="utf-8") as f:
                self._apply_saved(json.load(f))
            return True
        except (OSError, ValueError, TypeError, AttributeError):
            return self._recover_config()

    def _recover_config(self):
        print(f"{THEMES['warning']}[!] The system configuration is corrupted.{THEMES['standard']}")
        corrupt = self.config_file + ".corrupt"
        try:
            os.replace(self.config_file, corrupt)
            print(f"    A copy was kept as {os.path.basename(corrupt)}")
        except OSError:
            pass
        if os.path.exists(self.backup_file):
            try:
                with open(self.backup_file, "r", encoding="utf-8") as f:
                    self._apply_saved(json.load(f))
                print("    Recovered from the backup.")
                self.save_system()
                time.sleep(2)
                return True
            except (OSError, ValueError, TypeError, AttributeError):
                pass
        print("    No valid backup found. Starting the installer.")
        time.sleep(2)
        return False

    def backup_system(self):
        self.save_system()
        if os.path.exists(self.config_file):
            try:
                shutil.copy(self.config_file, self.backup_file)
            except OSError as e:
                self._print_buf(f"Error: {e}")
                return
            self.set_notify("💾 Backup successfully created")
            self._print_buf("System data backed up to " + os.path.basename(self.backup_file))
        else:
            self._print_buf("Error: There is no config file to back up.")

    def restore_system(self):
        if not os.path.exists(self.backup_file):
            self._print_buf("Error: No backup file found.")
            return
        try:
            with open(self.backup_file, "r", encoding="utf-8") as f:
                json.load(f)
        except (OSError, ValueError):
            self._print_buf("Error: the backup file is corrupted.")
            return
        if input("This replaces ALL current data with the backup. Continue? [y/N] ").strip().lower() != "y":
            self._print_buf("Restore cancelled.")
            return
        shutil.copy(self.backup_file, self.config_file)
        if not self.load_system():
            self._print_buf("Error: could not load the backup.")
            return
        if self.current_user in self.users_db:
            self.user_data = self.users_db[self.current_user]
            self.theme_prefix = THEMES.get(self.user_data.get("theme", "cyber"), THEMES["cyber"])
            self.set_notify("🔄 System restored")
            self._print_buf("System restored from the backup.")
        elif self.current_user != "root":
            self._print_buf("Your account does not exist in the backup. Logging out.")
            self.current_state = "os_login"
        else:
            self._print_buf("System restored from the backup.")

    # ------------------------------------------------------------------
    # Permissions & file safety
    # ------------------------------------------------------------------
    def _is_admin(self, is_sudo=False):
        return is_sudo or self.current_user == "root"

    def _is_system_file(self, path):
        try:
            real = os.path.realpath(path)
        except (OSError, ValueError):
            return False
        protected = {self.config_file, self.backup_file, self.config_file + ".tmp", self.config_file + ".corrupt"}
        if SCRIPT_PATH:
            protected.add(SCRIPT_PATH)
        return real in {os.path.realpath(p) for p in protected}

    def _is_critical_dir(self, path):
        real = os.path.realpath(path)
        if os.path.dirname(real) == real or real == os.path.realpath(os.path.expanduser("~")):
            return True
        base = os.path.realpath(BASE_DIR)
        return base == real or base.startswith(real + os.sep)

    def _can_write(self, path, is_sudo=False):
        if self._is_system_file(path) and not self._is_admin(is_sudo):
            self._print_buf("Permission denied. System file requires root/sudo access.")
            return False
        return True

    def _service_up(self, pid, label):
        if pid in self.processes:
            return True
        self._print_buf(f"{label}: required service is not running. Restart DiOS to recover it.")
        return False

    def _verify_password(self, user, pwd):
        if user == "root":
            return check_password(pwd, self.root_hash)
        record = self.users_db.get(user)
        return bool(record) and check_password(pwd, record.get("password_hash", ""))

    # ------------------------------------------------------------------
    # Mail helper
    # ------------------------------------------------------------------
    def _send_mail(self, record, sender, subject, body, **extra):
        inbox = record.setdefault("inbox", [])
        mail = {"id": max((m.get("id", 0) for m in inbox), default=0) + 1,
                "from": sender, "subject": subject, "body": body, "read": False}
        mail.update(extra)
        inbox.append(mail)
        return mail

    # ------------------------------------------------------------------
    # BIOS & boot animation
    # ------------------------------------------------------------------
    def check_f12(self):
        if HAS_WINDOWS_API and msvcrt.kbhit():
            key = msvcrt.getch()
            if key in (b"\x00", b"\xe0") and msvcrt.kbhit():
                return msvcrt.getch() == b"\x86"
        return False

    def boot_sequence(self, target_state="os", skip_bios=False):
        self.processes = dict(DEFAULT_PROCESSES)
        self.boot_time = time.time()
        self.set_4_3_resolution()
        self._clear_screen()
        print(f"{THEMES['neon']}          ❖          {THEMES['standard']}")
        print(f"{THEMES['cyber']}      DiOS Core      {THEMES['standard']}")
        print(f"{THEMES['cyber']}--- TGK BIOS v1.0.6 ---{THEMES['standard']}")
        print("Initializing Hardware (Dynamic Display Native)...")
        self.beep(1200, 200)

        boot_time = 3.0 if skip_bios else 10.0
        start = time.time()
        modules = ["CPU Logs", "RAM Check", "Mounting Storage", "Loading Kernel", "Loading UI", "Mounting FS"]
        entered_bios = False
        while time.time() - start < boot_time:
            progress = int(((time.time() - start) / boot_time) * 100)
            bar = "█" * (progress // 2) + "-" * (50 - (progress // 2))
            if random.random() > 0.8:
                sys.stdout.write(f"\r[OK] {random.choice(modules)} loaded at {hex(random.randint(0x1000, 0xFFFF))}\n")
            hint = "" if skip_bios else " | Press F12 for BIOS..."
            sys.stdout.write(f"\r{THEMES['matrix']}[{bar}] {progress}%{hint}{THEMES['standard']}")
            sys.stdout.flush()
            if not skip_bios and self.check_f12():
                entered_bios = True
                break
            time.sleep(0.1)
        print("\n\nBoot sequence complete.")
        time.sleep(0.5)
        self.current_state = "bios" if entered_bios else target_state

    def shutdown_sequence(self, target_state="power_off"):
        self.save_system()
        self._clear_screen()
        self.beep(400, 300)
        print(f"{THEMES['warning']}Initiating System Shutdown...{THEMES['standard']}")
        duration = 5.0
        start = time.time()
        while time.time() - start < duration:
            progress = int(((time.time() - start) / duration) * 100)
            bar = "█" * (progress // 2) + "-" * (50 - (progress // 2))
            sys.stdout.write(f"\r{THEMES['warning']}[{bar}] {progress}% {THEMES['standard']}")
            sys.stdout.flush()
            time.sleep(0.1)
        print("\nSystem Halted.")
        time.sleep(1)
        self.current_state = target_state

    def display_boot_banner(self):
        self._clear_screen()
        print(f"{THEMES['cyber']}")
        print("==================================================")
        print(f"                 DiOS {self.version}              ")
        print("==================================================")
        print(f"{THEMES['standard']}")
        print("Welcome to DiOS. System booted successfully.")
        print("Type 'help' to see a list of available commands.\n")
        input(f"{THEMES['cyber']}[Press Enter to start the Desktop]{THEMES['standard']}")

    def run_bios(self):
        blue = THEMES["retro"]
        while True:
            self._clear_screen()
            print(f"{blue}======================================")
            print("        TGK DiOS BIOS UTILITY         ")
            print("======================================")
            print("1. System Information\n2. Boot Priority\n3. Hardware Monitor\n4. Exit & Reboot")
            print(f"======================================{RESET}")
            choice = input("Select > ").strip()
            if choice == "1":
                print(f"OS: DiOS {self.version}")
                print(f"Accounts: {len(self.users_db)}")
                input("Enter...")
            elif choice == "2":
                print("[1] DiOS Virtual Drive")
                input("Enter...")
            elif choice == "3":
                print(f"CPU Temp: {random.randint(35, 45)}°C")
                print(f"Battery : {self.battery}%")
                input("Enter...")
            elif choice == "4":
                self.current_state = "boot"
                break

    # ------------------------------------------------------------------
    # Installation chain
    # ------------------------------------------------------------------
    def _install_header(self):
        self._clear_screen()
        print(f"{THEMES['neon']}❖ DiOS INSTALLATION WIZARD ❖{THEMES['standard']}")

    def run_install_step_1(self):
        self._install_header()
        print("Step 1: Information Gathering...")
        time.sleep(2.5)
        print("Gathering system parameters and preparing disk partitions...")
        time.sleep(2.5)
        print("Step 2: Preparation for installation...")
        time.sleep(2.5)
        print("\nRebooting computer to initialize installer environment...")
        time.sleep(3)
        self.current_state = "install_reboot_1"

    def run_install_step_3(self):
        self._install_header()
        print("Step 3: System Installation...")
        for i in range(1, 101, 7):
            bar = "█" * (i // 5) + "-" * (20 - (i // 5))
            sys.stdout.write(f"\rInstalling Core Components... [{bar}] {i}%")
            sys.stdout.flush()
            time.sleep(0.4)
        sys.stdout.write(f"\rInstalling Core Components... [{'█' * 20}] 100%\n")
        print("Installation of core files complete.\nRebooting computer to apply system changes...")
        time.sleep(3)
        self.current_state = "install_reboot_2"

    def run_install_step_4(self):
        self._install_header()
        print("Step 4: Finishing installation...")
        time.sleep(2)
        print("Configuring hardware profiles...")
        time.sleep(2)
        print("Setting up virtual file systems...")
        time.sleep(2)
        print("\nFinalizing setup... Rebooting computer one last time...")
        time.sleep(3)
        self.current_state = "install_reboot_3"

    def _username_error(self, name):
        if not name:
            return "Username cannot be empty."
        if not re.fullmatch(r"[\w.\-]{1,20}", name):
            return "Use 1-20 letters, digits, '_', '.' or '-' (no spaces)."
        if name.lower() in RESERVED_NAMES or name.lower() in {u.lower() for u in self.users_db}:
            return "That username is not available."
        return None

    def _ask_new_password(self, allow_cancel=True):
        """Ask for a new password twice. Returns None if the user cancelled."""
        while True:
            hint = " (min 3 characters" + (", empty to cancel)" if allow_cancel else ")")
            pwd = self._read_password("Set password" + hint + ": ")
            if not pwd and allow_cancel:
                return None
            if len(pwd) < 3:
                print("Password is too short.")
                continue
            if pwd == self._read_password("Confirm password: "):
                return pwd
            print("Passwords do not match. Try again.")

    def run_install_register(self):
        self._install_header()
        print("Welcome to your new operating system. Let's create your first account.")
        time.sleep(1)
        self.users_db = {}
        while True:
            name = input("Enter your username: ").strip()
            error = self._username_error(name)
            if not error:
                break
            print(error)
        country = input("Enter your country: ").strip() or "Unknown"
        pwd = self._ask_new_password(allow_cancel=False)

        self.users_db[name] = self._new_user_record(name, country, pwd, coins=STARTER_COINS)
        self.current_user = name
        self.user_data = self.users_db[name]
        self.root_hash = hash_password("root")
        self.save_system()
        print("Registration complete! Loading desktop...")
        print(f"{THEMES['edu_gold']}🎁 SYSTEM GIFT: You received a starter pack of {STARTER_COINS} "
              f"Diamond Coins!{THEMES['standard']}")
        time.sleep(3)
        self._start_session(name)
        self.current_state = "os"

    # ------------------------------------------------------------------
    # Accounts & sessions
    # ------------------------------------------------------------------
    def create_new_user(self):
        print(f"\n{THEMES['neon']}--- CREATE NEW ACCOUNT ---{THEMES['standard']}")
        name = input("Enter new username: ").strip()
        error = self._username_error(name)
        if error:
            print(error)
            time.sleep(1.5)
            return
        pwd = self._ask_new_password()
        if pwd is None:
            print("Cancelled.")
            time.sleep(1)
            return
        country = input("Country: ").strip() or "Unknown"
        self.users_db[name] = self._new_user_record(name, country, pwd, coins=0)
        self.save_system()
        print(f"Account '{name}' created successfully!")
        self._log(f"account created: {name}")
        time.sleep(1.5)

    def _root_data(self):
        if self.root_record is None:
            self.root_record = {"name": "root", "country": "-", "coins": 0, "level": 99, "xp": 0,
                                "title": "SYSTEM GOD", "installed_apps": [], "wallpaper": "black",
                                "theme": "warning", "taskbar_color": "neon", "aliases": {}, "autostart": "",
                                "dynamic_resolution": True, "sound": True, "notifications": [], "inbox": [],
                                "themes_owned": list(THEMES.keys()), "contacts": {"1": "CodeMind AI"}}
        return self.root_record

    def _start_session(self, name):
        if name == "root":
            self.current_user = "root"
            self.user_data = self._root_data()
            self.theme_prefix = THEMES["warning"]
            self.set_notify("🛡️ Logged in as ROOT")
            if check_password("root", self.root_hash):
                self.set_notify("⚠ Default root password in use - run 'passwd' to change it")
            return
        self.current_user = name
        self.user_data = self.users_db[name]
        self.update_title()
        self.theme_prefix = THEMES.get(self.user_data.get("theme", "cyber"), THEMES["cyber"])
        if self.user_data.get("last_seen_version") != self.version:
            self._send_mail(self.user_data, "DiOS Team", f"DiOS updated to {self.version}",
                            "\n".join(CHANGELOG[2:]))
            self.user_data["last_seen_version"] = self.version
            self.set_notify(f"📧 System updated to {self.version}. See your mail or type 'changelog'.")
        self.set_notify(f"👋 Welcome back, {self.user_data.get('title', 'Novice')} {name}")

    def login(self):
        """Returns True when a user logged in, False if the machine was powered off."""
        failures = 0
        while True:
            self._clear_screen()
            print(f"{THEMES['cyber']}❖ DiOS {self.version} Login ❖{THEMES['standard']}")
            print("Available accounts:")
            for u in self.users_db:
                print(f" - {u}")
            print("\nType 'new' to create a new account, or 'shutdown' to power off.")

            name = input("\nUsername: ").strip()
            if name.lower() == "new":
                self.create_new_user()
                continue
            if name.lower() == "shutdown":
                self.current_state = "power_off"
                return False

            pwd = self._read_password("Password: ")
            if name in self.users_db and check_password(pwd, self.users_db[name].get("password_hash", "")):
                self._log(f"login: {name}")
                self._start_session(name)
                return True
            if name == "root" and check_password(pwd, self.root_hash):
                self._log("login: root")
                self._start_session("root")
                return True

            failures += 1
            self._log(f"failed login for '{name}'")
            self.beep(400, 200)
            print("Access Denied or User Not Found.\n")
            time.sleep(min(failures * 1.5, 8))

    def _switch_user(self, name):
        self.save_system()
        if name == "root":
            self.current_user = "root"
            self.user_data = self._root_data()
            self.theme_prefix = THEMES["warning"]
        else:
            self.current_user = name
            self.user_data = self.users_db[name]
            self.theme_prefix = THEMES.get(self.user_data.get("theme", "cyber"), THEMES["cyber"])
        self._log(f"switched user to {name}")
        self._print_buf(f"Switched to {name}.")

    def lock_screen(self):
        self._clear_screen()
        print(f"{THEMES['warning']}🔒 SYSTEM LOCKED 🔒{THEMES['standard']}")
        print(f"User: {self.current_user}")
        while True:
            try:
                pwd = self._read_password("Enter password to unlock: ")
            except KeyboardInterrupt:
                print("\nThe system is locked.")  # Ctrl+C must not bypass the lock
                continue
            except EOFError:
                if sys.stdin.isatty():
                    continue
                break  # stdin is gone (piped input ended): nothing left to wait for
            if self._verify_password(self.current_user, pwd):
                self.set_notify("System unlocked")
                break
            self.beep(400, 200)
            print("Access Denied.\n")

    # ------------------------------------------------------------------
    # Admin panel
    # ------------------------------------------------------------------
    def run_admin_panel(self):
        self._clear_screen()
        self.beep(1000, 500)
        while True:
            print(f"{THEMES['warning']}--- DiOS ROOT ADMIN PANEL ---")
            print("[users] View DB | [logs] Sys Logs | [reset] Factory Reset | [home] Reboot to OS")
            print("[mutant.exe] Execute Biometric Override Protocol")

            cmd = input("root@dios:~# ").strip().lower()
            if cmd == "home":
                self.current_state = "shutdown_to_os"
                break
            elif cmd == "users":
                print(f"Total Users: {len(self.users_db)}")
                for u, rec in self.users_db.items():
                    print(f"- {u}  (level {rec.get('level', 1)}, {rec.get('coins', 0)} coins)")
            elif cmd == "logs":
                if not self.syslog:
                    for i in range(3):
                        print(f"kernel: memory block {hex(i * 2048)} clear")
                for line in self.syslog[-15:]:
                    print(line)
            elif cmd == "reset":
                if input("Type 'YES' to reset: ") == "YES":
                    if os.path.exists(self.config_file):
                        os.remove(self.config_file)
                    self.users_db, self.user_data = {}, {}
                    self.current_user, self.syslog = "Guest", []
                    self.root_hash = hash_password("root")
                    self.current_state = "boot"
                    break
            elif cmd == "mutant.exe":
                print(f"\n{THEMES['neon']}>>> EXECUTING MUTANT.EXE OVERRIDE <<<")
                print(">>> INJECTING BIO-KERNEL MODULES...")
                print(f">>> PLEASE STAND BY FOR 9 SECONDS...{THEMES['standard']}")
                for _ in range(9):
                    self.beep(1500, 50)
                    time.sleep(1)
                self.current_state = "boot_med_os"
                break
            elif cmd:
                self._print_unknown(cmd)
            print(RESET)

    # ------------------------------------------------------------------
    # MEDICINE OS
    # ------------------------------------------------------------------
    def boot_med_os_sequence(self):
        self._clear_screen()
        print(f"{THEMES['med_cyan']}========================================")
        print("  DIAMONDS MEDICINE OS - KERNEL BOOT")
        print(f"========================================{RESET}")
        self.beep(800, 400)

        boot_time = 11.0
        start = time.time()
        tasks = ["Loading Bio-Database", "Syncing MRI Drivers", "Initializing Blood Analyzer",
                 "Connecting to Global Health Net", "Booting DNA Sequencer"]
        while time.time() - start < boot_time:
            progress = int(((time.time() - start) / boot_time) * 100)
            bar = "▓" * (progress // 2) + "░" * (50 - (progress // 2))
            if random.random() > 0.85:
                sys.stdout.write(f"\r{THEMES['med_cyan']}[MEDICAL] {random.choice(tasks)}... OK\n")
            sys.stdout.write(f"\r{THEMES['med_white']}[{bar}] {progress}% {THEMES['standard']}")
            sys.stdout.flush()
            time.sleep(0.1)
        print(f"\n\n{THEMES['med_cyan']}Welcome to Diamonds Medicine OS.{THEMES['standard']}")
        time.sleep(1)
        self.current_state = "med_os"

    def _med_pharmacy(self):
        inv = self.user_data.setdefault("pharmacy_inventory", {"Paracetamol": 5, "Antibiotics": 2})
        print(f"\n--- D-MED PHARMACY --- | Coins: {self.user_data.get('coins', 0)}")
        print("Your inventory: " + (", ".join(f"{k} x{v}" for k, v in inv.items() if v > 0) or "empty"))
        for k, (label, cost, _) in MED_CATALOG.items():
            print(f"[{k}] {label} - {cost} Coins")
        choice = input("Select item ID to buy (or Q to exit): ").strip()
        if choice in MED_CATALOG:
            _, cost, item = MED_CATALOG[choice]
            if self.user_data.get("coins", 0) >= cost:
                self.user_data["coins"] -= cost
                inv[item] = inv.get(item, 0) + 1
                self.save_system()
                print(f"Purchased {item}!")
            else:
                print("Not enough Diamond Coins.")
        input("Press Enter...")

    def _med_prescribe(self):
        patient = input("Enter patient name: ").strip()
        meds = input("Enter medication: ").strip()
        if not patient or not meds:
            print("Patient and medication are required.")
            return
        inv = self.user_data.setdefault("pharmacy_inventory", {"Paracetamol": 5, "Antibiotics": 2})
        stock = next((k for k in inv if k.lower() == meds.lower()), None)
        if stock is None or inv[stock] < 1:
            print(f"{THEMES['med_red']}Out of stock: {meds}. Buy it in the pharmacy or synthesize it in the Lab.{RESET}")
            return
        inv[stock] -= 1
        print(f"\n{THEMES['med_white']}--- PRESCRIPTION ---")
        print(f"Attending: Dr. {self.current_user}")
        print(f"Patient: {patient}")
        print(f"Rx: {stock}")
        print(f"Signature: Validated by D-MED OS{THEMES['standard']}")
        self.earn(coins=5)
        print("💰 Prescription filed: +5 Coins")

    def run_med_os_loop(self):
        self._clear_screen()
        print(f"{THEMES['med_cyan']}⚕️ DIAMONDS MEDICINE OS (D-MED) ⚕️")
        print(f"User: Dr. {self.current_user} | Status: Online")
        print("Type 'help' for medical tools or '1345' to return to DiOS.")
        print("-" * 50 + RESET)
        self.user_data.setdefault("pharmacy_inventory", {"Paracetamol": 5, "Antibiotics": 2})

        while self.current_state == "med_os":
            cmd = input(f"{THEMES['med_cyan']}D-MED> {RESET}").strip().lower()

            if cmd == "1345":
                print("Disconnecting from Medical Net...")
                time.sleep(1)
                self.current_state = "shutdown_to_os"
                break
            elif cmd == "help":
                print("database       - View registered patients")
                print("blood_test     - Run simulated hematology scan")
                print("mri_scan       - Run simulated neural/body scan")
                print("dna_sequence   - Analyze DNA sequences")
                print("vitals_monitor - Real-time patient telemetry")
                print("prescribe      - Fill a prescription (uses pharmacy stock)")
                print("notes          - Open Medical Notepad")
                print("diagnose       - Diagnose patient symptoms")
                print("pharmacy       - Buy medical supplies for the clinic")
                print("1345           - Exit Med OS")
            elif cmd == "diagnose":
                symptoms, accepted = random.choice(MED_CASES)
                print(f"\n[URGENT] Patient reports: {symptoms}")
                ans = input("Enter your diagnosis: ").strip()
                if answer_matches(ans, accepted):
                    print("Correct diagnosis! Treatment administered.")
                    print("💰 You earned 30 Diamond Coins!")
                    self.earn(coins=30, xp=25)
                else:
                    print(f"Incorrect diagnosis. The correct answer was: {accepted[0]}")
                input("Press Enter...")
            elif cmd == "pharmacy":
                self._med_pharmacy()
            elif cmd == "database":
                print("1. John Doe (ID: 8812) - Stable\n2. Jane Smith (ID: 9921) - Needs Review")
            elif cmd == "blood_test":
                print("Running simulated blood panel...")
                time.sleep(1.5)
                wbc = random.uniform(3.5, 12.0)
                hgb = random.uniform(10.0, 18.0)
                plt = random.randint(100, 450)
                print(f"WBC (Leukocytes): {wbc:.1f} x10^9/L " + ("(HIGH)" if wbc > 10.5 else "(Normal)"))
                print(f"HGB (Hemoglobin): {hgb:.1f} g/dL " + ("(LOW)" if hgb < 12.0 else "(Normal)"))
                print(f"PLT (Platelets) : {plt} x10^9/L (Normal)")
            elif cmd == "mri_scan":
                print("Initializing MRI Simulation...")
                for i in range(5):
                    print(f"Scanning layer {i + 1}...")
                    time.sleep(0.5)
                print(f"{THEMES['med_cyan']}Scan Complete. No anomalies detected.{RESET}")
            elif cmd == "dna_sequence":
                print("Initializing DNA Sequencer...")
                for i in range(3):
                    print(f"Sequence block {i + 1}: {''.join(random.choices('ATCG', k=20))}")
                    time.sleep(0.5)
                print(f"{THEMES['med_cyan']}Analysis Complete: No genetic mutations detected.{RESET}")
            elif cmd == "vitals_monitor":
                print("Connecting to Patient Telemetry... (Press Ctrl+C to exit)")
                try:
                    for _ in range(7):
                        sys.stdout.write(f"\rHeart Rate: {random.randint(65, 90)} BPM | "
                                         f"SpO2: {random.randint(96, 100)}%   ")
                        sys.stdout.flush()
                        time.sleep(1)
                    print("\nDisconnecting telemetry...")
                except KeyboardInterrupt:
                    print("\nTelemetry interrupted.")
            elif cmd == "prescribe":
                self._med_prescribe()
                input("\nPress Enter...")
            elif cmd == "notes":
                print("Opening medical notepad...")
                time.sleep(0.5)
                self.edit_file("medical_notes.txt")
            elif not cmd:
                continue
            else:
                self._print_unknown(cmd)

    # ------------------------------------------------------------------
    # EDUCATION OS
    # ------------------------------------------------------------------
    def boot_edu_os_sequence(self):
        self._clear_screen()
        print(f"{THEMES['edu_gold']}========================================")
        print("  DIAMONDS EDUCATION OS - STARTING")
        print(f"========================================{RESET}")
        self.beep(900, 300)
        time.sleep(0.5)
        self.beep(1200, 400)

        boot_time = 8.0
        start = time.time()
        tasks = ["Loading Curriculum", "Syncing Textbooks", "Preparing Virtual Labs", "Setting up Linguistics",
                 "Loading Gamification Core"]
        while time.time() - start < boot_time:
            progress = int(((time.time() - start) / boot_time) * 100)
            bar = "▓" * (progress // 2) + "░" * (50 - (progress // 2))
            if random.random() > 0.85:
                sys.stdout.write(f"\r{THEMES['edu_gold']}[EDU] {random.choice(tasks)}... OK\n")
            sys.stdout.write(f"\r{THEMES['med_white']}[{bar}] {progress}% {THEMES['standard']}")
            sys.stdout.flush()
            time.sleep(0.1)
        print(f"\n\n{THEMES['edu_gold']}Welcome to Diamonds Education OS.{THEMES['standard']}")
        time.sleep(1)
        self.current_state = "edu_os"

    def _edu_question(self, tasks, reward=10):
        question, answers = random.choice(tasks)
        print(f"\nQuestion: {question}")
        while True:
            ans = input("Answer (or 'hint'): ").strip()
            if ans.lower() != "hint":
                break
            tickets = self.user_data.get("hint_tickets", 0)
            if tickets > 0:
                self.user_data["hint_tickets"] = tickets - 1
                self.save_system()
                print(f"💡 Hint: the answer starts with '{answers[0][0]}' and has {len(answers[0])} "
                      f"characters. (Hint Tickets left: {tickets - 1})")
            else:
                print("You have no Hint Tickets. Buy them in the Knowledge Shop or the DIAM Store.")
        if answer_matches(ans, answers):
            print(f"Correct! +{reward} Coins")
            self.earn(coins=reward, xp=reward * 2)
        else:
            print(f"Incorrect. Acceptable answers: {', '.join(answers)}")
        input("Press Enter...")

    def _play_word_audio(self, word):
        print(f"🔊 [AUDIO SIMULATION] {word}")
        if HAS_WINDOWS_API and self.user_data.get("sound", True):
            for ch in word:
                try:
                    winsound.Beep(400 + (ord(ch) % 40) * 20, 120)
                except Exception:
                    break

    def _edu_languages(self):
        print("--- Foreign Languages ---")
        langs = list(FOREIGN_WORDS)
        for i, lang in enumerate(langs, 1):
            print(f"[{i}] {lang}")
        choice = input("Select language (or 0 to cancel): ").strip()
        if not (choice.isdigit() and 1 <= int(choice) <= len(langs)):
            return
        lang = langs[int(choice) - 1]
        english, answers = random.choice(FOREIGN_WORDS[lang])
        ans = input(f"\nTranslate '{english}' to {lang}: ").strip()
        if answer_matches(ans, answers):
            print("Correct! +15 Coins")
            self.earn(coins=15, xp=30)
        else:
            print(f"Incorrect. A correct translation is '{answers[0]}'.")
        self._play_word_audio(answers[0])
        input("Press Enter...")

    def _edu_math(self):
        a, b = random.randint(1, 50), random.randint(1, 50)
        symbol, func = random.choice([("+", operator.add), ("-", operator.sub), ("*", operator.mul)])
        if symbol == "*":
            a, b = random.randint(2, 12), random.randint(2, 12)
        correct = func(a, b)
        ans = input(f"Solve: {a} {symbol} {b} = ?\nAnswer: ").strip()
        if ans == str(correct):
            print("Correct! +10 Coins")
            self.earn(coins=10, xp=20)
        else:
            print(f"Incorrect. The answer is {correct}.")
        input("Press Enter...")

    def _edu_games(self):
        self._clear_screen()
        print(f"{THEMES['neon']}🎮 EDU MINI-GAMES 🎮{THEMES['standard']}")
        print("[1] Math Sprint (Solve 5 fast math problems)")
        print("[2] Word Scramble (English Vocabulary)")
        print("[3] Trivia Mix (5 random questions from all subjects)")
        choice = input("Select Game (or 0 to exit): ").strip()
        if choice == "1":
            print("MATH SPRINT: 5 Questions. Ready? Go!")
            score = 0
            for _ in range(5):
                a, b = random.randint(1, 20), random.randint(1, 20)
                if input(f"{a} + {b} = ? ").strip() == str(a + b):
                    score += 1
            print(f"Sprint over! You got {score}/5 correct. Earned {score * 5} Coins.")
            self.earn(coins=score * 5, xp=score * 10)
            input("Press Enter...")
        elif choice == "2":
            word = random.choice(SCRAMBLE_WORDS)
            scrambled = word
            while scrambled == word:
                scrambled = "".join(random.sample(word, len(word)))
            print(f"Unscramble this word: {scrambled}")
            if input("Your answer: ").strip().lower() == word:
                print("Correct! +15 Coins")
                self.earn(coins=15, xp=30)
            else:
                print(f"Incorrect! The word was: {word}")
            input("Press Enter...")
        elif choice == "3":
            score = 0
            for n, (question, answers) in enumerate(random.sample(ALL_TASKS, 5), 1):
                if answer_matches(input(f"Q{n}: {question}\n> "), answers):
                    score += 1
                    print("Correct!")
                else:
                    print(f"Wrong. Answer: {answers[0]}")
            print(f"Trivia over! {score}/5 correct. Earned {score * 6} Coins.")
            self.earn(coins=score * 6, xp=score * 12)
            input("Press Enter...")

    def _edu_shop(self):
        self._clear_screen()
        print(f"{THEMES['edu_gold']}🛒 KNOWLEDGE SHOP 🛒{THEMES['standard']}")
        print(f"Your Balance: {self.user_data.get('coins', 0)} Diamond Coins")
        print("Boost your learning experience!")
        print("-" * 30)
        print("[1] XP Boost (x2 XP for all tasks) - 100 Coins")
        print(f"[2] Hint Ticket (reveals a hint during a question) - {HINT_TICKET_PRICE} Coins "
              f"[Owned: {self.user_data.get('hint_tickets', 0)}]")
        print("[0] Return")
        choice = input("Select item to buy: ").strip()
        coins = self.user_data.get("coins", 0)
        if choice == "1":
            if self.user_data.get("xp_boost", False):
                print("You already have an active XP Boost!")
            elif coins < 100:
                print("Not enough coins.")
            else:
                self.user_data["coins"] -= 100
                self.user_data["xp_boost"] = True
                self.save_system()
                print("🎉 XP Boost Activated! You now earn double XP.")
        elif choice == "2":
            if coins < HINT_TICKET_PRICE:
                print("Not enough coins.")
            else:
                self.user_data["coins"] -= HINT_TICKET_PRICE
                self.user_data["hint_tickets"] = self.user_data.get("hint_tickets", 0) + 1
                self.save_system()
                print(f"💡 Hint Ticket purchased! You now have {self.user_data['hint_tickets']}.")
        input("Press Enter...")

    def _edu_lab(self):
        self._clear_screen()
        print(f"{THEMES['med_cyan']}🧪 VIRTUAL CHEMISTRY LAB & PHARMA-BRIDGE 🧪{THEMES['standard']}")
        print("Mix elements to make discoveries. Medicines are synced with D-MED!")
        print("Available elements: " + ", ".join(f"{s} ({n})" for s, n in LAB_ELEMENTS.items()))
        print("\nEnter elements separated by spaces (e.g. 'C H O'). Enter '0' to leave.")
        mix = input("Mix > ").strip().split()
        if not mix or mix[0] == "0":
            return
        elements = [e.capitalize() for e in mix]  # "NA" / "na" -> "Na"
        unknown = [e for e in elements if e not in LAB_ELEMENTS]
        if unknown:
            print(f"Unknown element(s): {', '.join(unknown)}")
            input("Press Enter...")
            return
        recipe = LAB_RECIPES.get(tuple(sorted(elements)))
        if recipe is None:
            print("💥 BOOM! Wrong proportions. The mixture exploded safely inside the protective chamber.")
        else:
            name, reward, dmed_key = recipe
            print(f"✨ SYNTHESIS SUCCESSFUL! Created: {name}!")
            print(f"Reward: +{reward} Coins, +{reward * 2} XP")
            if dmed_key:
                inv = self.user_data.setdefault("pharmacy_inventory", {"Paracetamol": 5, "Antibiotics": 2})
                inv[dmed_key] = inv.get(dmed_key, 0) + 1
                print(f"📦 [BRIDGE] 1 unit of {dmed_key} was shipped to the D-MED pharmacy!")
            self.earn(coins=reward, xp=reward * 2)
        input("Press Enter...")

    def run_edu_os_loop(self):
        while self.current_state == "edu_os":
            self._clear_screen()
            print(f"{THEMES['edu_gold']}🎓 DIAMONDS EDUCATION OS 🎓")
            lvl = self.user_data.setdefault("level", 1)
            title = self.user_data.setdefault("title", "Novice")
            print(f"Student: [{lvl}] {title} {self.current_user} | Coins: {self.user_data.get('coins', 0)}"
                  f" | Hint Tickets: {self.user_data.get('hint_tickets', 0)}")
            print("Select Subject or Game:")
            print("[1] English               [2] Foreign Languages (Audio)")
            print("[3] Physics               [4] Chemistry")
            print("[5] History               [6] Biology")
            print("[7] Geography             [8] Social Studies / Nature")
            print("[9] Informatics           [10] Mathematics")
            print("[11] Logic & Algorithms   [12] Mini-Games (Fun Learning!)")
            print(f"{THEMES['neon']}[13] Knowledge Shop{THEMES['standard']}")
            print(f"{THEMES['med_cyan']}[14] Virtual Chemistry Lab{THEMES['standard']}")
            print("[0] Exit to DiOS")
            print("-" * 50 + RESET)

            cmd = input("EDU> ").strip()
            if cmd == "0":
                print("Closing textbook...")
                time.sleep(1)
                self.current_state = "shutdown_to_os"
                break
            elif cmd in EDU_SUBJECTS:
                self._edu_question(EDU_SUBJECTS[cmd][1])
            elif cmd == "2":
                self._edu_languages()
            elif cmd == "10":
                self._edu_math()
            elif cmd == "11":
                print("--- Logic & Algorithms ---")
                self._edu_question(LOGIC_TASKS, reward=20)
            elif cmd == "12":
                self._edu_games()
            elif cmd == "13":
                self._edu_shop()
            elif cmd == "14":
                self._edu_lab()
            elif cmd:
                print("Unknown option.")
                time.sleep(0.8)

    # ------------------------------------------------------------------
    # Menu, help, profile
    # ------------------------------------------------------------------
    def show_menu(self):
        self._print_buf("=" * 30)
        self._print_buf(f"❖ DiOS MAIN MENU | User: {self.current_user}")
        self._print_buf("=" * 30)
        self._print_buf("📌 TASKBAR APPS:")
        for item in ("settings", "files", "browser", "store", "mail", "notepad"):
            self._print_buf(f"   - {item}")
        self._print_buf("   - paint     (ASCII Art)")
        self._print_buf("-" * 30)
        self._print_buf("⚙️ SYSTEM COMMANDS:")
        self._print_buf("   - resolution (Screen setup)")
        self._print_buf("   - lock       (Lock Screen)")
        self._print_buf("   - exit       (Log Out)")
        self._print_buf("   - new_user   (Create Account)")
        self._print_buf("   - notifications")
        self._print_buf("   - profile    (View Stats)")
        self._print_buf("   - full_help  (All commands)")
        self._print_buf("=" * 30)

    def show_help(self):
        lines = [f"DiOS {self.version} commands  (type 'full_help' for descriptions):"]
        for group, cmds in HELP_GROUPS:
            lines.append(f" {group:<9}: " + "  ".join(cmds))
        self._output(lines)

    def show_full_help(self):
        lines = [f"DiOS {self.version} - full command reference"]
        for group, cmds in HELP_GROUPS:
            lines.append("")
            lines.append(f"[{group}]")
            for c in cmds:
                lines.append(f"  {c:<14} {COMMAND_DOCS.get(c, '')}")
        self._output(lines)

    def run_profile(self):
        with self._app("Profile"):
            d = self.user_data
            lvl, xp = d.get("level", 1), d.get("xp", 0)
            needed = lvl * 100
            filled = max(0, min(20, int(xp / needed * 20)))
            rows = [f"Title: {d.get('title', 'Novice')}", f"Level: {lvl}", f"Coins: {d.get('coins', 0)}",
                    f"XP:    {xp} / {needed}", f"Prog:  [{'█' * filled}{'-' * (20 - filled)}]",
                    f"XP Boost: {'ACTIVE' if d.get('xp_boost', False) else 'INACTIVE'}",
                    f"Hint Tickets: {d.get('hint_tickets', 0)}"]
            self._clear_screen()
            for line in self._box(f"STUDENT PROFILE: {self.current_user}", rows):
                print(line)
            input("Press Enter to close profile...")

    def run_calendar(self, parts=None, is_sudo=False):
        now = datetime.now()
        month, year = now.month, now.year
        args = parts[1:] if parts else []
        try:
            if len(args) >= 1:
                month = int(args[0])
            if len(args) >= 2:
                year = int(args[1])
            if not (1 <= month <= 12 and 1 <= year <= 9999):
                raise ValueError
        except ValueError:
            self._print_buf("Usage: calendar [month 1-12] [year]")
            return
        self._print_buf(f"{THEMES['neon']}--- SYSTEM CALENDAR ---{THEMES['standard']}")
        self._print_buf(f"{calendar.month_name[month]} {year}".center(20))
        self._print_buf("Mo Tu We Th Fr Sa Su")
        for week in calendar.Calendar(calendar.MONDAY).monthdayscalendar(year, month):
            cells = []
            for day in week:
                if day == 0:
                    cells.append("  ")
                elif (day, month, year) == (now.day, now.month, now.year):
                    cells.append(f"\033[7m{day:2d}\033[27m")
                else:
                    cells.append(f"{day:2d}")
            self._print_buf(" ".join(cells))

    def run_weather(self):
        conditions = [("☀️  Sunny", 20, 35), ("🌧️  Raining", 10, 22), ("🌩️  Thunderstorm", 15, 25),
                      ("☁️  Cloudy", 12, 28), ("❄️  Snowing", -10, 2)]
        # The weather stays the same for a whole hour instead of changing on every command
        rng = random.Random(datetime.now().strftime("%Y%m%d%H") + str(self.user_data.get("country", "")))
        cond = rng.choice(conditions)
        temp = rng.randint(cond[1], cond[2])
        self._print_buf(f"{THEMES['cyber']}--- LOCAL WEATHER ---{THEMES['standard']}")
        self._print_buf(f"Location: {self.user_data.get('country', 'Unknown')}")
        self._print_buf(f"Condition: {cond[0]}")
        self._print_buf(f"Temperature: {temp}°C")
        self._print_buf("Data sourced from DiOS Geo-Satellite.")

    def run_sysmon(self):
        with self._app("SysMon"):
            self._clear_screen()
            print(f"{THEMES['matrix']}📊 SYSTEM MONITOR (Visual Mode){THEMES['standard']}")
            print("Press Ctrl+C to exit the monitor (it closes by itself after 10 seconds)")
            print(f"Processes: {len(self.processes)} | Battery: {self.battery}%")
            try:
                for _ in range(10):
                    cpu, ram = random.randint(5, 100), random.randint(30, 100)
                    cpu_bar = "█" * (cpu // 5) + "-" * (20 - cpu // 5)
                    ram_bar = "█" * (ram // 5) + "-" * (20 - ram // 5)
                    sys.stdout.write(f"\rCPU: [{cpu_bar}] {cpu:3d}% | RAM: [{ram_bar}] {ram:3d}%  ")
                    sys.stdout.flush()
                    time.sleep(1)
            except KeyboardInterrupt:
                pass
            print("\nMonitor closed.")
            time.sleep(0.5)

    def run_resolution(self):
        with self._app("Resolution"):
            while True:
                self._clear_screen()
                cols, lines = shutil.get_terminal_size(fallback=(80, 24))
                dynamic = self.user_data.get("dynamic_resolution", True)
                print(f"{THEMES['cyber']}🖥️ DiOS DISPLAY MANAGER 🖥️{THEMES['standard']}")
                print(f"Detected physical window bounds: {cols} columns x {lines} rows")
                print("-" * 40)
                print(f"DiOS {self.version} supports responsive monitor scaling.")
                print(f"Dynamic Desktop Scaling: {'[ON]' if dynamic else '[OFF]'}")
                print("\n[1] Toggle Dynamic Scaling\n[Q] Return to Desktop")
                choice = input("> ").strip().lower()
                if choice == "q":
                    break
                if choice == "1":
                    self.user_data["dynamic_resolution"] = not dynamic
                    self.save_system()
                    self.set_notify(f"Scaling set to: {'ON' if not dynamic else 'OFF'}")

    # ------------------------------------------------------------------
    # Processes & network
    # ------------------------------------------------------------------
    def run_ps(self):
        self._print_buf("PID   TTY      TIME     CMD")
        for pid, name in self.processes.items():
            self._print_buf(f"{pid:<5} pts/0    00:00:01 {name}")
        self._print_buf(f"{300:<5} pts/1    00:00:00 dios_shell ({self.current_user})")
        if self.active_app:
            self._print_buf(f"{301:<5} pts/1    00:00:00 {self.active_app.lower()}")

    def run_kill(self, pid_str, is_sudo=False):
        try:
            pid = int(pid_str)
        except ValueError:
            self._print_buf("Usage: kill <pid>")
            return
        if pid == 1:
            self._print_buf("kill: Cannot kill kernel process")
        elif pid in self.processes:
            if pid < 200 and not self._is_admin(is_sudo):
                self._print_buf("kill: Permission denied. Use sudo.")
            else:
                self._log(f"process {pid} killed by {self.current_user}")
                self._print_buf(f"Process {pid} ({self.processes.pop(pid)}) terminated.")
        else:
            self._print_buf(f"kill: ({pid}) - No such process")

    def run_ping(self, target):
        if not self._service_up(PID_NET, "ping"):
            return
        if not re.fullmatch(r"[\w.\-:]+", target):
            self._print_buf(f"ping: invalid host '{target}'")
            return
        self._print_buf(f"Pinging {target} with 32 bytes of data:")
        sent = lost = 0
        for _ in range(4):
            time.sleep(0.4)
            sent += 1
            if random.random() < 0.05:
                lost += 1
                self._print_buf("Request timed out.")
            else:
                self._print_buf(f"Reply from {target}: bytes=32 time={random.randint(12, 105)}ms TTL=54")
        self._print_buf(f"Packets: sent={sent}, received={sent - lost}, lost={lost}")

    def _unique_name(self, name):
        if not os.path.exists(name):
            return name
        n = 1
        while os.path.exists(f"{name}.{n}"):
            n += 1
        return f"{name}.{n}"

    def run_wget(self, url):
        if not self._service_up(PID_NET, "wget"):
            return
        self._print_buf(f"Connecting to {url}...")
        time.sleep(1)
        name = os.path.basename(url.split("?")[0].rstrip("/\\"))
        if not name or name in (".", ".."):
            name = "index.html"
        name = re.sub(r"[^\w.\-]", "_", name)[:60]
        if self._is_system_file(name):
            self._print_buf("wget: refusing to overwrite a system file.")
            return
        name = self._unique_name(name)
        try:
            with open(name, "w", encoding="utf-8") as f:
                f.write(f"Source: {url}\nWelcome to the DiOS Network!")
        except OSError as e:
            self._print_buf(f"wget: {e}")
            return
        self._print_buf(f"100% [===================>] Saved '{name}'")

    def run_ssh(self, target):
        with self._app("Terminal"):
            if not self._service_up(PID_NET, "ssh"):
                return
            server = self.fake_servers.get(target)
            if server is None:
                self._print_buf(f"ssh: Could not resolve hostname {target.split('@')[-1]}")
                return
            self._clear_screen()
            for attempt in range(3):
                if input(f"{target}'s password: ") == server["password"]:
                    break
                print("Permission denied, please try again.")
            else:
                self._print_buf("ssh: Too many authentication failures.")
                return
            user, host = target.split("@", 1)
            print(f"Access granted.\nWelcome to {target} Terminal. Type 'help' for commands.")
            while True:
                line = input(f"{THEMES['neon']}{user}@{host}:~$ {THEMES['standard']}").strip()
                words = line.split()
                if not words:
                    continue
                cmd, args = words[0], words[1:]
                if cmd == "exit":
                    break
                elif cmd == "help":
                    print("ls | cat <file> | get <file> (download) | whoami | exit")
                elif cmd == "whoami":
                    print(user)
                elif cmd == "ls":
                    print("  ".join(server["files"]))
                elif cmd == "cat" and args:
                    print(server["files"].get(args[0], "File not found."))
                elif cmd == "get" and args:
                    if args[0] not in server["files"]:
                        print("File not found.")
                    else:
                        local = self._unique_name(re.sub(r"[^\w.\-]", "_", args[0]))
                        with open(local, "w", encoding="utf-8") as f:
                            f.write(server["files"][args[0]])
                        print(f"Downloaded '{args[0]}' as '{local}'.")
                else:
                    print(f"{cmd}: command not found")
            self._print_buf(f"Connection to {host} closed.")

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------
    def _pick(self, options, prompt):
        raw = input(prompt).strip().lower()
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1]
        if raw in options:
            return raw
        if raw:
            print("Not found.")
            time.sleep(1)
        return None

    def _contrast_ok(self, theme=None, wallpaper=None, taskbar=None):
        d = self.user_data
        theme = theme or d.get("theme", "cyber")
        wallpaper = wallpaper or d.get("wallpaper", "black")
        taskbar = taskbar or d.get("taskbar_color", "neon")
        bg = WALLPAPERS.get(wallpaper, "\033[40m")
        if low_contrast(THEMES.get(theme, ""), bg) or low_contrast(THEMES.get(taskbar, ""), bg):
            print("That combination would be unreadable (text colour = background colour).")
            time.sleep(1.5)
            return False
        return True

    def run_settings(self):
        with self._app("Settings"):
            while True:
                self._clear_screen()
                sound = "ON" if self.user_data.get("sound", True) else "OFF"
                print("⚙️ SETTINGS")
                print("[1] SysInfo  [2] Theme  [3] Wallpaper")
                print(f"[4] Taskbar color  [5] Sound ({sound})  [6] Change password")
                print("[Q] Exit")
                choice = input("> ").strip().lower()
                d = self.user_data
                if choice == "q":
                    break
                elif choice == "1":
                    up = int(time.time() - self.boot_time)
                    print(f"❖ OS: DiOS {self.version}")
                    print(f"❖ User: {self.current_user} ({d.get('country', '-')})")
                    print(f"❖ Level: {d.get('level', 1)} | Title: {d.get('title', 'Novice')}")
                    print(f"❖ Diamond Coins: {d.get('coins', 0)}")
                    print(f"❖ Battery: {self.battery}% | Uptime: {up // 60}m {up % 60}s")
                    print(f"❖ Accounts: {len(self.users_db)} | Folder: {os.getcwd()}")
                    input("Press Enter...")
                elif choice == "2":
                    owned = d.get("themes_owned", [])
                    print("Owned themes: " + ", ".join(f"[{i}] {t}" for i, t in enumerate(owned, 1)))
                    pick = self._pick(owned, "Theme (number or name, Enter to cancel) > ")
                    if pick in THEMES and self._contrast_ok(theme=pick):
                        d["theme"] = pick
                        self.theme_prefix = THEMES[pick]
                        self.save_system()
                        self.set_notify("Theme updated")
                    elif pick and pick not in THEMES:
                        print("Theme not found or not purchased! Check the Store.")
                        input("...")
                elif choice == "3":
                    names = list(WALLPAPERS)
                    print("  ".join(f"[{i}] {n}" for i, n in enumerate(names, 1)))
                    pick = self._pick(names, "Wallpaper (number or name, Enter to cancel) > ")
                    if pick and self._contrast_ok(wallpaper=pick):
                        d["wallpaper"] = pick
                        self.save_system()
                        self.set_notify("Wallpaper updated")
                elif choice == "4":
                    owned = d.get("themes_owned", [])
                    print("Taskbar colours: " + ", ".join(f"[{i}] {t}" for i, t in enumerate(owned, 1)))
                    pick = self._pick(owned, "Colour (number or name, Enter to cancel) > ")
                    if pick in THEMES and self._contrast_ok(taskbar=pick):
                        d["taskbar_color"] = pick
                        self.save_system()
                        self.set_notify("Taskbar colour updated")
                elif choice == "5":
                    d["sound"] = not d.get("sound", True)
                    self.save_system()
                    self.set_notify(f"Sound {'ON' if d['sound'] else 'OFF'}")
                elif choice == "6":
                    self.cmd_passwd(["passwd"], False)
                    input("Press Enter...")

    # ------------------------------------------------------------------
    # Mail
    # ------------------------------------------------------------------
    def run_mail(self):
        with self._app("Mail"):
            inbox = self.user_data.setdefault("inbox", [])
            while True:
                self._clear_screen()
                unread = sum(1 for m in inbox if not m.get("read"))
                print(f"📧 DiOS MAIL CLIENT | {len(inbox)} messages, {unread} unread")
                print("-" * 50)
                for mail in inbox:
                    mark = "[*]" if not mail.get("read") else "[ ]"
                    print(f"ID: {mail['id']} {mark} From: {mail['from']} | Subj: {mail['subject']}")
                print("-" * 50)
                parts = input("Commands: [read <id>] [del <id>] [clear = delete read mail] [q] Exit > ") \
                    .strip().lower().split()
                if not parts:
                    continue
                if parts[0] == "q":
                    break
                if parts[0] == "clear":
                    inbox[:] = [m for m in inbox if not m.get("read") or ("reward" in m and not m.get("claimed"))]
                    continue
                if parts[0].isdigit():  # a bare id means "read"
                    parts = ["read", parts[0]]
                if len(parts) != 2 or not parts[1].isdigit() or parts[0] not in ("read", "del"):
                    continue
                mail = next((m for m in inbox if m["id"] == int(parts[1])), None)
                if mail is None:
                    print("No such message.")
                    time.sleep(0.8)
                    continue
                if parts[0] == "read":
                    mail["read"] = True
                    self._clear_screen()
                    print(f"--- Message {mail['id']} ---\nFrom: {mail['from']}\nSubject: {mail['subject']}\n")
                    print(mail["body"] + "\n" + "-" * 20)
                    input("Press Enter to return...")
                    if "reward" in mail and not mail.get("claimed"):
                        mail["claimed"] = True
                        self.user_data["coins"] = self.user_data.get("coins", 0) + mail["reward"]
                        self.set_notify(f"💰 +{mail['reward']} Coins!")
                        print(f"You claimed {mail['reward']} Diamond Coins! New Balance: {self.user_data['coins']}")
                        input("Press Enter...")
                else:
                    inbox.remove(mail)
                    print("Message deleted.")
                    time.sleep(0.5)
            self.save_system()

    # ------------------------------------------------------------------
    # Notepad, editor, paint
    # ------------------------------------------------------------------
    def run_notepad(self):
        with self._app("Notepad"):
            self._clear_screen()
            print(f"{THEMES['cyber']}❖ DiOS NOTEPAD ❖{THEMES['standard']}")
            name = input("Enter filename to open/create (e.g. notes.txt): ").strip()
            if name:
                self.edit_file(name)

    def edit_file(self, filename, is_sudo=False):
        if not self._can_write(filename, is_sudo):
            return
        if os.path.isdir(filename):
            self._print_buf(f"edit: '{filename}' is a directory.")
            return
        lines = []
        if os.path.exists(filename):
            try:
                with open(filename, "r", encoding="utf-8") as f:
                    lines = f.readlines()
            except (OSError, UnicodeDecodeError):
                self._print_buf(f"edit: cannot open '{filename}' (binary or unreadable file).")
                return
        dirty = False
        with self._app("Editor"):
            while True:
                self._clear_screen()
                print(f"--- EDITING: {filename}{' *' if dirty else ''} ---")
                for i, line in enumerate(lines, 1):
                    print(f"{i:>3}: {line.rstrip(chr(10))}")
                cmd = input("[a] add | [e N] edit | [i N] insert before | [d N] delete | [s] save | [q] quit > ") \
                    .strip().lower().split()
                if not cmd:
                    continue
                op, arg = cmd[0], (int(cmd[1]) if len(cmd) > 1 and cmd[1].isdigit() else None)
                in_range = arg is not None and 1 <= arg <= len(lines)
                if op == "q":
                    if dirty and input("Discard unsaved changes? [y/N] ").strip().lower() != "y":
                        continue
                    break
                elif op == "s":
                    try:
                        with open(filename, "w", encoding="utf-8") as f:
                            f.writelines(lines)
                        self.set_notify("File saved")
                    except OSError as e:
                        self._print_buf(f"edit: {e}")
                    break
                elif op == "a":
                    if lines and not lines[-1].endswith("\n"):
                        lines[-1] += "\n"
                    lines.append(input("New line: ") + "\n")
                    dirty = True
                elif op == "e" and in_range:
                    print(f"Old: {lines[arg - 1].rstrip(chr(10))}")
                    lines[arg - 1] = input("New: ") + "\n"
                    dirty = True
                elif op == "i" and in_range:
                    lines.insert(arg - 1, input("New line: ") + "\n")
                    dirty = True
                elif op == "d" and in_range:
                    del lines[arg - 1]
                    dirty = True

    def run_paint(self, is_sudo=False):
        with self._app("Paint"):
            self._clear_screen()
            print(f"{THEMES['neon']}🎨 DiOS Paint (ASCII Edition) 🎨{THEMES['standard']}")
            name = input("Enter filename to save drawing (e.g. art.asc): ").strip()
            if not name or not self._can_write(name, is_sudo):
                return
            print("Draw using ASCII characters (#, *, @). Type 'EOF' on a new line to save and exit.")
            art = []
            while True:
                line = input("| ")
                if line.strip() == "EOF":
                    break
                art.append(line + "\n")
            try:
                with open(name, "w", encoding="utf-8") as f:
                    f.writelines(art)
                self.set_notify(f"Artwork saved as {name}")
            except OSError as e:
                self._print_buf(f"paint: {e}")

    # ------------------------------------------------------------------
    # Store, games
    # ------------------------------------------------------------------
    def run_store(self):
        with self._app("Store"):
            while True:
                d = self.user_data
                installed = d.setdefault("installed_apps", [])
                self._clear_screen()
                print(f"💎 DIAM STORE | Balance: {d.get('coins', 0)} Coins")
                items = {"1": ("Construction Sim", "construction", 0, "app"),
                         "2": ("Hint Ticket (Education OS helper)", "hint_ticket", HINT_TICKET_PRICE, "item"),
                         "3": ("Number Guess App", "number_guess", 20, "app")}
                print("\n--- AVAILABLE SOFTWARE & ITEMS ---")
                for key, (label, ident, price, kind) in items.items():
                    if kind == "app":
                        status = "[Installed]" if ident in installed else f"({price} Coins)"
                    else:
                        status = f"[Owned: {d.get('hint_tickets', 0)}] ({price} Coins)"
                    print(f"[{key}] {label:<36} {status}")
                print("\n[T] Themes Store | [Q] Exit Store")
                choice = input("Select Option > ").strip().lower()

                if choice == "q":
                    break
                if choice == "t":
                    self._store_themes()
                elif choice in items:
                    label, ident, price, kind = items[choice]
                    if kind == "app" and ident in installed:
                        print("Already installed.")
                    elif d.get("coins", 0) < price:
                        print("Not enough Coins!")
                    elif kind == "app":
                        d["coins"] -= price
                        installed.append(ident)
                        self.save_system()
                        self.set_notify(f"Installed: {label}")
                    else:
                        d["coins"] -= price
                        d["hint_tickets"] = d.get("hint_tickets", 0) + 1
                        self.save_system()
                        self.set_notify(f"Purchased 1 Hint Ticket! Total: {d['hint_tickets']}")
                    time.sleep(1)

    def _store_themes(self):
        d = self.user_data
        owned = d.setdefault("themes_owned", list(DEFAULT_THEMES))
        self._clear_screen()
        print("--- THEMES SHOP ---")
        for key, (label, ident, price) in THEME_SHOP.items():
            status = "[Unlocked]" if ident in owned else f"({price} Coins)"
            print(f"[{key}] {label:<20} {status}")
        pick = input("Buy Theme ID (or Q to go back) > ").strip()
        if pick in THEME_SHOP:
            label, ident, price = THEME_SHOP[pick]
            if ident in owned:
                print("You already own this theme.")
            elif d.get("coins", 0) < price:
                print("Not enough coins.")
            else:
                d["coins"] -= price
                owned.append(ident)
                self.save_system()
                self.set_notify(f"Unlocked Theme: {label}")
            time.sleep(1)

    def play_number_guess(self):
        if "number_guess" not in self.user_data.get("installed_apps", []):
            self._print_buf("Install it from the Store first.")
            return
        with self._app("Game"):
            self._clear_screen()
            print("🎲 NUMBER GUESSER 🎲")
            target, attempts = random.randint(1, 100), 0
            while True:
                guess = input("Guess a number between 1 and 100 (or Q to quit) > ").strip().lower()
                if guess == "q":
                    break
                if not guess.isdigit() or not 1 <= int(guess) <= 100:
                    print("Enter a whole number from 1 to 100.")
                    continue
                attempts += 1
                value = int(guess)
                if value < target:
                    print("Too low!")
                elif value > target:
                    print("Too high!")
                else:
                    earned = max(10, 50 - attempts * 5)
                    print(f"Correct! In {attempts} attempts. Earned {earned} Coins!")
                    self.earn(coins=earned, xp=10)
                    input("Press Enter...")
                    break

    def run_construction_sim(self):
        if "construction" not in self.user_data.get("installed_apps", []):
            self._print_buf("Install it from the Store first.")
            return
        with self._app("SimCity"):
            goal, pop, funds, shops, turn = 30, 0, 100, 0, 1
            while pop < goal:
                income = 4 + shops * 8 + pop // 2
                print(f"\nTurn {turn} | Population: {pop}/{goal} | Funds: {funds} | Shops: {shops} | "
                      f"Income/turn: {income}")
                cmd = input("[H] House (20, +5 pop)  [S] Shop (30, +8 income)  [W] Wait  [Q] Quit > ").strip().lower()
                if cmd == "q":
                    return
                if cmd == "h" and funds >= 20:
                    funds, pop = funds - 20, pop + 5
                elif cmd == "s" and funds >= 30:
                    funds, shops = funds - 30, shops + 1
                elif cmd in ("h", "s"):
                    print("Not enough funds - wait for more income.")
                    continue
                elif cmd != "w":
                    continue
                funds += income
                turn += 1
            print(f"🏙️ Your city reached {goal} citizens in {turn - 1} turns!")
            self.earn(xp=15)
            input("Press Enter...")

    # ------------------------------------------------------------------
    # Browser, calculator, messenger, antivirus
    # ------------------------------------------------------------------
    def run_browser(self):
        with self._app("Browser"):
            if not self._service_up(PID_NET, "browser"):
                return
            self._clear_screen()
            print(f"🌐 DiOS BROWSER {self.version}")
            print("Type a site (try dios.net), 'help' for known sites, 'min' to minimize, 'q' to quit.")
            while True:
                url = input("URL (min/q) > ").lower().strip()
                if url == "q":
                    break
                if url == "min":
                    self.set_notify("Browser minimized")
                    break
                if url == "help":
                    print("Known sites: " + ", ".join(list(WEB_PAGES) + ["news.dios.net"]))
                    continue
                if not url:
                    continue
                site = re.sub(r"^(https?://)?(www\.)?", "", url).rstrip("/")
                if site == "news.dios.net":
                    page = ["=== DiOS News ==="] + ["* " + h for h in random.sample(NEWS_HEADLINES, 3)]
                else:
                    page = WEB_PAGES.get(site)
                print("Loading...")
                time.sleep(0.4)
                if page is None:
                    print(f"ERR_NAME_NOT_RESOLVED: '{site}' could not be found.")
                else:
                    print("\n".join(page))

    def run_calculator(self):
        with self._app("Calc"):
            self._clear_screen()
            print("🔢 DiOS Extended Calculator  (functions from 'math', constants pi/e, 'ans' = last result)")
            names = {"ans": 0}
            while True:
                expr = input("Calc (min/q) > ").strip()
                if expr == "q":
                    break
                if expr == "min":
                    self.set_notify("Calculator minimized")
                    break
                if not expr:
                    continue
                try:
                    result = safe_eval(expr, names)
                    names["ans"] = result
                    print(f"Result: {result}")
                except ZeroDivisionError:
                    print("Error: division by zero")
                except SyntaxError:
                    print("Error: invalid syntax")
                except (ValueError, TypeError, OverflowError, ArithmeticError) as e:
                    print(f"Error: {e}")

    def _chat_reply(self, contact, text):
        low = text.lower()
        if contact == "CodeMind AI":
            for words, reply in AI_RULES:
                if any(w in low for w in words):
                    return reply
            return random.choice(AI_FALLBACK)
        return random.choice(CHAT_REPLIES["Alex (Friend)"])

    def run_messages(self):
        with self._app("Messenger"):
            contacts = self.user_data.setdefault("contacts", {"1": "Alex (Friend)", "2": "CodeMind AI"})
            while True:
                self._clear_screen()
                print("💬 DiOS MESSENGER")
                for key, name in contacts.items():
                    print(f"[{key}] {name}")
                cmd = input("Contact ID to chat, [+] Add, [Q] Exit > ").strip().lower()
                if cmd == "q":
                    break
                if cmd == "+":
                    name = input("Name: ").strip()
                    if name:
                        key = str(max([int(k) for k in contacts if k.isdigit()] or [0]) + 1)
                        contacts[key] = name
                        self.save_system()
                elif cmd in contacts:
                    name = contacts[cmd]
                    print(f"--- Chat with {name} (type /q to leave) ---")
                    while True:
                        text = input("You: ").strip()
                        if text == "/q":
                            break
                        if text:
                            print(f"{name}: {self._chat_reply(name, text)}")

    def run_antivirus(self):
        with self._app("AntiVirus"):
            inbox = self.user_data.setdefault("inbox", [])
            while True:
                threats = [m for m in inbox if m.get("from") == "Unknown"]
                choice = input(f"🛡️ [1] Scan  [2] Clean ({len(threats)} known threats)  [Q] Exit > ").strip().lower()
                if choice == "q":
                    break
                if choice == "1":
                    try:
                        files = os.listdir(os.getcwd())
                    except OSError:
                        files = []
                    total = max(1, len(files))
                    for i, name in enumerate(files, 1):
                        sys.stdout.write(f"\rScanning files... [{'█' * (i * 20 // total)}{'-' * (20 - i * 20 // total)}] "
                                         f"{i}/{total}  ")
                        sys.stdout.flush()
                        time.sleep(0.03)
                    print(f"\nScanned {len(files)} files and {len(inbox)} mail messages.")
                    print(f"Threats found: {len(threats)} (spam mail)" if threats else "Clean!")
                elif choice == "2":
                    if not threats:
                        print("Nothing to clean.")
                    else:
                        inbox[:] = [m for m in inbox if m.get("from") != "Unknown"]
                        self.save_system()
                        self.set_notify(f"🛡️ Removed {len(threats)} spam message(s)")
                        print(f"Removed {len(threats)} threat(s).")

    # ------------------------------------------------------------------
    # Bank
    # ------------------------------------------------------------------
    def _parse_amount(self, parts, usage):
        if len(parts) < 3 or not parts[2].isdigit() or int(parts[2]) <= 0:
            self._print_buf(f"Usage: {usage}  (amount must be a positive whole number)")
            return None
        return int(parts[2])

    def run_bank(self, parts):
        with self._app("Bank"):
            d = self.user_data
            for key in ("coins", "bank_deposit", "bank_loan"):
                d.setdefault(key, 0)
            action = parts[1].lower() if len(parts) > 1 else "status"

            if action == "status":
                left = BANK_TICK_COMMANDS - d.get("bank_timer", 0)
                self._print_buf("=== DiOS Central Bank ===")
                self._print_buf(f"Wallet : {d['coins']} Diamond Coins")
                self._print_buf(f"Deposit: {d['bank_deposit']} Coins (+{int(BANK_DEPOSIT_RATE * 100)}% "
                                f"every {BANK_TICK_COMMANDS} commands)")
                self._print_buf(f"Loan   : {d['bank_loan']} Coins (+{int(BANK_LOAN_RATE * 100)}% "
                                f"every {BANK_TICK_COMMANDS} commands, limit {BANK_LOAN_LIMIT})")
                self._print_buf(f"Next interest in {left} command(s).")
                self._print_buf("Usage: bank deposit|withdraw|loan|repay <amount> | bank transfer <user> <amount>")
            elif action == "deposit":
                amt = self._parse_amount(parts, "bank deposit <amount>")
                if amt is None:
                    return
                if d["coins"] < amt:
                    self._print_buf("Not enough coins in your wallet.")
                else:
                    d["coins"] -= amt
                    d["bank_deposit"] += amt
                    self._print_buf(f"Moved {amt} coins to your savings deposit.")
            elif action == "withdraw":
                amt = self._parse_amount(parts, "bank withdraw <amount>")
                if amt is None:
                    return
                if d["bank_deposit"] < amt:
                    self._print_buf("You do not have that many coins on deposit.")
                else:
                    d["bank_deposit"] -= amt
                    d["coins"] += amt
                    self._print_buf(f"You withdrew {amt} coins from the deposit.")
            elif action == "loan":
                amt = self._parse_amount(parts, "bank loan <amount>")
                if amt is None:
                    return
                if d["bank_loan"] + amt > BANK_LOAN_LIMIT:
                    self._print_buf(f"Loan denied. Maximum debt is {BANK_LOAN_LIMIT} coins.")
                else:
                    d["bank_loan"] += amt
                    d["coins"] += amt
                    self._print_buf(f"Loan approved! {amt} coins were added to your wallet.")
            elif action == "repay":
                amt = self._parse_amount(parts, "bank repay <amount>")
                if amt is None:
                    return
                pay = min(amt, d["bank_loan"])
                if d["bank_loan"] == 0:
                    self._print_buf("You have no active loans.")
                elif d["coins"] < pay:
                    self._print_buf("Not enough coins in your wallet for this payment.")
                else:
                    d["coins"] -= pay
                    d["bank_loan"] -= pay
                    self._print_buf(f"You repaid {pay} coins of your loan.")
            elif action == "transfer" or (len(parts) == 3 and parts[1] in self.users_db):
                # "bank transfer <user> <amount>"  (the old "bank <user> <amount>" still works)
                args = parts[2:] if action == "transfer" else parts[1:]
                if len(args) != 2 or not args[1].isdigit() or int(args[1]) <= 0:
                    self._print_buf("Usage: bank transfer <user> <amount>")
                    return
                target, amt = args[0], int(args[1])
                if target not in self.users_db:
                    self._print_buf("Target user not found.")
                elif target == self.current_user:
                    self._print_buf("You cannot transfer coins to yourself.")
                elif d["coins"] < amt:
                    self._print_buf("Insufficient Diamond Coins.")
                else:
                    d["coins"] -= amt
                    self.users_db[target]["coins"] = self.users_db[target].get("coins", 0) + amt
                    self._send_mail(self.users_db[target], "DiOS Bank", "Incoming transfer",
                                    f"{self.current_user} sent you {amt} Diamond Coins.")
                    self._print_buf(f"Successfully transferred {amt} coins to {target}.")
            else:
                self._print_buf("Unknown sub-command. Available: status, deposit, withdraw, loan, repay, transfer")
                return
            self.save_system()

    def _bank_tick(self):
        """Interest is applied once per command typed by the user."""
        d = self.user_data
        if self.current_user in ("Guest", "root"):
            return
        d["bank_timer"] = d.get("bank_timer", 0) + 1
        if d["bank_timer"] < BANK_TICK_COMMANDS:
            return
        d["bank_timer"] = 0
        if d.get("bank_deposit", 0) > 0:
            interest = max(1, int(d["bank_deposit"] * BANK_DEPOSIT_RATE))
            d["bank_deposit"] += interest
            self.set_notify(f"📈 Bank: interest accrued on the deposit (+{interest} Coins)")
        if d.get("bank_loan", 0) > 0:
            tax = max(1, int(d["bank_loan"] * BANK_LOAN_RATE))
            d["bank_loan"] += tax
            self.set_notify(f"📉 Bank: interest accrued on the loan (+{tax} Coins debt)")

    def run_update(self):
        self._print_buf(f"Checking for updates... Current version: {self.version}")
        time.sleep(1)
        server_version = VERSION  # simulated update server
        if parse_version(self.version) >= parse_version(server_version):
            self._print_buf("✅ You are on the latest version.")
        else:
            self._print_buf(f"📥 Update found: {server_version}! Restart DiOS to apply it.")

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def _split_flags(self, parts):
        flags, args = set(), []
        for p in parts[1:]:
            if p.startswith("-") and len(p) > 1 and not p[1:].isdigit():
                flags.update(p[1:])
            else:
                args.append(p)
        return flags, args

    # --- system -------------------------------------------------------
    def cmd_version(self, parts, is_sudo):
        self._print_buf(f"DiOS {self.version}")
        self._print_buf(f"Python {sys.version.split()[0]} on {sys.platform}")
        if self.saved_version:
            self._print_buf(f"Data file written by: {self.saved_version}")

    def cmd_time(self, parts, is_sudo):
        up = int(time.time() - self.boot_time)
        self._print_buf(f"🕒 System Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        self._print_buf(f"Uptime: {up // 3600}h {up % 3600 // 60}m {up % 60}s")

    def cmd_charge(self, parts, is_sudo):
        self.battery = 100
        self._battery_warned.clear()
        self.set_notify("Battery fully charged ⚡")

    def cmd_notifications(self, parts, is_sudo):
        if len(parts) > 1 and parts[1].lower() == "clear":
            self.user_data["notifications"] = []
            self._print_buf("Notifications cleared.")
            return
        self._clear_screen()
        print(f"📬 NOTIFICATION CENTER | {self.current_user}")
        print("=" * 40)
        notes = self.user_data.get("notifications", [])
        if not notes:
            print("No recent notifications.")
        for note in notes[:15]:
            print(note)
        print("=" * 40)
        input("Press Enter to return...")

    def cmd_history(self, parts, is_sudo):
        if len(parts) > 1 and parts[1].lower() == "clear":
            self.command_history.clear()
            self._print_buf("History cleared.")
            return
        self._print_buf("--- Command History ---")
        start = max(0, len(self.command_history) - 15)
        for idx, line in enumerate(self.command_history[start:], start + 1):
            self._print_buf(f"{idx}: {line}")

    def cmd_restart(self, parts, is_sudo):
        self.current_state = "shutdown_to_os"

    def cmd_shutdown(self, parts, is_sudo):
        self.current_state = "power_off"

    def cmd_exit(self, parts, is_sudo):
        self.save_system()
        self._log(f"logout: {self.current_user}")
        self.screen_buffer.clear()
        self.command_history.clear()
        self.current_state = "os_login"

    def cmd_moryak(self, parts, is_sudo):
        self.save_system()
        self._print_buf(f"{THEMES['warning']}>>> INITIATING PROJECT MORYAK...")
        self.render_desktop()
        for i in range(6, 0, -1):
            print(f"Rebooting to Education OS in {i} seconds...")
            self.beep(600, 100)
            time.sleep(1)
        self.current_state = "boot_edu_os"

    def cmd_admin(self, parts, is_sudo):
        if not self._is_admin(is_sudo):
            if not self._verify_password("root", self._read_password("Root password: ")):
                self._log(f"admin panel: access denied for {self.current_user}")
                self._print_buf("Access denied.")
                self.beep(400, 250)
                return
        self._log(f"admin panel opened by {self.current_user}")
        self.save_system()
        self.current_state = "shutdown_to_admin"

    # --- accounts -----------------------------------------------------
    def cmd_users(self, parts, is_sudo):
        self._print_buf("Accounts:")
        for name in self.users_db:
            self._print_buf(f"  {name}{'  (you)' if name == self.current_user else ''}")
        self._print_buf("  root" + ("  (you)" if self.current_user == "root" else ""))

    def cmd_su(self, parts, is_sudo):
        target = parts[1] if len(parts) > 1 else "root"
        if target != "root" and target not in self.users_db:
            self._print_buf(f"su: user {target} does not exist")
            return
        if not self._is_admin(is_sudo):
            if not self._verify_password(target, self._read_password("Password: ")):
                self._log(f"su failed: {self.current_user} -> {target}")
                self._print_buf("su: Authentication failure")
                return
        self._switch_user(target)

    def cmd_sudo(self, parts, is_sudo):
        if len(parts) < 2:
            self._print_buf("Usage: sudo <command>")
            return
        if not self._is_admin(is_sudo):
            pwd = self._read_password(f"[sudo] password for {self.current_user}: ")
            if not (self._verify_password(self.current_user, pwd) or self._verify_password("root", pwd)):
                self._log(f"sudo failed for {self.current_user}")
                self._print_buf("Sorry, try again.")
                return
        self._log(f"sudo by {self.current_user}: {' '.join(parts[1:])}")
        self._dispatch(parts[1:], True)

    def cmd_passwd(self, parts, is_sudo):
        target = parts[1] if len(parts) > 1 else self.current_user
        admin = self._is_admin(is_sudo)
        if target != self.current_user and not admin:
            self._print_buf("passwd: permission denied.")
            return
        if target != "root" and target not in self.users_db:
            self._print_buf(f"passwd: user {target} does not exist")
            return
        if not admin and not self._verify_password(target, self._read_password("Current password: ")):
            self._print_buf("passwd: Authentication failure")
            return
        new = self._ask_new_password()
        if new is None:
            self._print_buf("passwd: cancelled.")
            return
        if target == "root":
            self.root_hash = hash_password(new)
        else:
            self.users_db[target]["password_hash"] = hash_password(new)
        self._log(f"password changed for {target} by {self.current_user}")
        self.save_system()
        self._print_buf(f"Password for {target} updated.")

    def cmd_redeem(self, parts, is_sudo):
        if len(parts) < 2:
            self._print_buf("Usage: redeem <code>")
            return
        code = parts[1].strip().lower()
        reward = REWARD_CODES.get(code)
        used = self.user_data.setdefault("redeemed", [])
        if reward is None:
            self._print_buf("Invalid code.")
        elif code in used:
            self._print_buf("You have already redeemed this code.")
        else:
            used.append(code)
            self.user_data["coins"] = self.user_data.get("coins", 0) + reward
            self.set_notify(f"🎁 Code accepted: +{reward} Coins!")
            self._print_buf(f"Code accepted! +{reward} Diamond Coins.")

    # --- files --------------------------------------------------------
    def cmd_files(self, parts, is_sudo):
        if not self._service_up(PID_VFS, "files"):
            return
        path = parts[1] if len(parts) > 1 else os.getcwd()
        lines = [f"--- FILE EXPLORER: {os.path.abspath(path)} ---"]
        try:
            names = sorted(os.listdir(path), key=lambda n: (not os.path.isdir(os.path.join(path, n)), n.lower()))
        except OSError as e:
            self._print_buf(f"Error: {e}")
            return
        for item in names:
            full = os.path.join(path, item)
            if os.path.isdir(full):
                lines.append(f"📂 {item}")
                continue
            icon = ("🐍" if item.endswith(".py") else "📜" if item.endswith(".dsh")
                    else "📦" if item.endswith(".zip") else "📄")
            try:
                size = os.path.getsize(full)
            except OSError:
                size = 0
            lines.append(f"{icon} {item}  ({size} B)")
        self._output(lines)

    def cmd_ls(self, parts, is_sudo):
        flags, args = self._split_flags(parts)
        path = args[0] if args else os.getcwd()
        try:
            names = sorted(os.listdir(path), key=str.lower)
        except OSError as e:
            self._print_buf(f"ls: {e}")
            return
        if "l" not in flags:
            self._output(["  ".join(n + ("/" if os.path.isdir(os.path.join(path, n)) else "") for n in names)
                          or "(empty)"])
            return
        lines = []
        for n in names:
            full = os.path.join(path, n)
            try:
                st = os.stat(full)
                kind = "d" if os.path.isdir(full) else "-"
                stamp = datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")
                lines.append(f"{kind} {st.st_size:>9}  {stamp}  {n}")
            except OSError:
                lines.append(f"? {'':>9}  {'':16}  {n}")
        self._output(lines or ["(empty)"])

    def cmd_cd(self, parts, is_sudo):
        target = parts[1] if len(parts) > 1 else os.path.expanduser("~")
        if target == "-":
            target = self.previous_dir
        before = os.getcwd()
        try:
            os.chdir(os.path.expanduser(target))
        except OSError as e:
            self._print_buf(f"Error: {e}")
            return
        self.previous_dir, self.current_dir = before, os.getcwd()
        self._print_buf(f"Changed directory to {self.current_dir}")

    def cmd_mkdir(self, parts, is_sudo):
        flags, args = self._split_flags(parts)
        if not args:
            self._print_buf("Usage: mkdir [-p] <directory_name>")
            return
        for name in args:
            try:
                os.makedirs(name, exist_ok=True) if "p" in flags else os.mkdir(name)
                self._print_buf(f"Directory '{name}' created.")
            except OSError as e:
                self._print_buf(f"Error: {e}")

    def cmd_touch(self, parts, is_sudo):
        if len(parts) < 2:
            self._print_buf("Usage: touch <file>")
            return
        for name in parts[1:]:
            if not self._can_write(name, is_sudo):
                continue
            try:
                with open(name, "a"):
                    os.utime(name, None)
            except OSError as e:
                self._print_buf(f"touch: {e}")

    def _transfer(self, parts, is_sudo, move):
        verb = "mv" if move else "cp"
        flags, args = self._split_flags(parts)
        if len(args) != 2:
            self._print_buf(f"Usage: {verb} [-f] <source> <destination>")
            return
        src, dest = args
        if not os.path.exists(src):
            self._print_buf(f"{verb}: '{src}' not found.")
            return
        if os.path.isdir(dest):
            dest = os.path.join(dest, os.path.basename(src.rstrip("/\\")))
        if not self._can_write(src, is_sudo) or not self._can_write(dest, is_sudo):
            return
        if os.path.exists(dest) and "f" not in flags:
            self._print_buf(f"{verb}: '{dest}' already exists (use -f to overwrite).")
            return
        try:
            if move:
                if os.path.isdir(src) and self._is_critical_dir(src):
                    self._print_buf("mv: refusing to move a critical directory.")
                    return
                shutil.move(src, dest)
            elif os.path.isdir(src):
                shutil.copytree(src, dest)
            else:
                shutil.copy2(src, dest)
            self._print_buf(f"{'Moved' if move else 'Copied'}: {src} -> {dest}")
        except (OSError, shutil.Error) as e:
            self._print_buf(f"{verb}: {e}")

    def cmd_cp(self, parts, is_sudo):
        self._transfer(parts, is_sudo, move=False)

    def cmd_mv(self, parts, is_sudo):
        self._transfer(parts, is_sudo, move=True)

    def cmd_rm(self, parts, is_sudo):
        flags, targets = self._split_flags(parts)
        if not targets:
            self._print_buf("Usage: rm [-rf] <file_or_directory> ...")
            return
        for target in targets:
            if not os.path.lexists(target):
                if "f" not in flags:
                    self._print_buf(f"rm: '{target}' not found.")
                continue
            if self._is_system_file(target):
                if not self._is_admin(is_sudo):
                    self._print_buf("rm: Permission denied.")
                    continue
                if input(f"'{target}' is a SYSTEM file. Delete anyway? [y/N] ").strip().lower() != "y":
                    continue
            try:
                if os.path.isdir(target) and not os.path.islink(target):
                    if os.path.realpath(target) == os.path.realpath(os.getcwd()):
                        self._print_buf("rm: cannot remove the current directory. Use 'cd ..' first.")
                        continue
                    if self._is_critical_dir(target):
                        self._print_buf(f"rm: refusing to remove critical directory '{target}'.")
                        continue
                    if "f" not in flags and input(
                            f"Delete directory '{target}' and everything in it? [y/N] ").strip().lower() != "y":
                        continue
                    shutil.rmtree(target)
                else:
                    os.remove(target)
                self._print_buf(f"Deleted: {target}")
            except OSError as e:
                self._print_buf(f"Error: {e}")

    def cmd_cat(self, parts, is_sudo):
        if len(parts) < 2:
            self._print_buf("Usage: cat <file>")
            return
        path = parts[1]
        if not os.path.isfile(path):
            self._print_buf("File not found.")
            return
        if not self._can_write(path, is_sudo):  # system files are root-only
            return
        try:
            with open(path, "rb") as f:
                if b"\0" in f.read(8192):
                    self._print_buf(f"cat: '{path}' is a binary file.")
                    return
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read().split("\n")
            if content and content[-1] == "":
                content.pop()
        except OSError as e:
            self._print_buf(f"Error reading file: {e}")
            return
        self._output([f"--- {path} ---"] + content + ["-" * (len(path) + 8)])

    def cmd_edit(self, parts, is_sudo):
        if len(parts) > 1:
            self.edit_file(parts[1], is_sudo)
        else:
            self._print_buf("Usage: edit <file>")

    def cmd_zip(self, parts, is_sudo):
        if len(parts) < 2:
            self._print_buf("Usage: zip <file_or_folder> [archive.zip]")
            return
        target = parts[1].rstrip("/\\")
        out = parts[2] if len(parts) > 2 else target + ".zip"
        if not out.lower().endswith(".zip"):
            out += ".zip"
        if not os.path.exists(target):
            self._print_buf(f"Target not found: {target}")
            return
        if not self._can_write(target, is_sudo) or not self._can_write(out, is_sudo):
            return
        self._print_buf(f"Compressing {target}...")
        out_real, count = os.path.realpath(out), 0
        try:
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
                if os.path.isdir(target):
                    parent = os.path.dirname(os.path.abspath(target))
                    for root, _, files in os.walk(target):
                        for name in files:
                            full = os.path.join(root, name)
                            if os.path.realpath(full) == out_real or self._is_system_file(full):
                                continue
                            zf.write(full, os.path.relpath(full, parent))
                            count += 1
                else:
                    zf.write(target, os.path.basename(target))
                    count = 1
        except OSError as e:
            self._print_buf(f"zip: {e}")
            return
        self._print_buf(f"Created archive: {out} ({count} file(s))")

    def cmd_unzip(self, parts, is_sudo):
        if len(parts) < 2:
            self._print_buf("Usage: unzip <file.zip> [destination]")
            return
        archive = parts[1]
        if not archive.lower().endswith(".zip") or not os.path.isfile(archive):
            self._print_buf("Archive not found.")
            return
        dest = parts[2] if len(parts) > 2 else archive[:-4]
        dest_real = os.path.realpath(dest)
        try:
            with zipfile.ZipFile(archive) as zf:
                if sum(i.file_size for i in zf.infolist()) > 50 * 1024 * 1024:
                    self._print_buf("unzip: archive is too large (limit 50 MB).")
                    return
                self._print_buf(f"Extracting {archive} to {dest}...")
                count = 0
                for info in zf.infolist():
                    target = os.path.realpath(os.path.join(dest, info.filename))
                    if target != dest_real and not target.startswith(dest_real + os.sep):
                        self._print_buf(f"Skipped unsafe path: {info.filename}")
                        continue
                    if self._is_system_file(target) and not self._is_admin(is_sudo):
                        self._print_buf(f"Skipped protected file: {info.filename}")
                        continue
                    zf.extract(info, dest)
                    count += 1
        except (zipfile.BadZipFile, OSError) as e:
            self._print_buf(f"unzip: {e}")
            return
        self._print_buf(f"Extraction complete ({count} item(s)).")

    # --- shell --------------------------------------------------------
    def cmd_echo(self, parts, is_sudo):
        redirect = next((i for i, p in enumerate(parts) if p in (">", ">>")), None)
        if redirect is None:
            self._print_buf(" ".join(parts[1:]))
            return
        if redirect + 1 >= len(parts):
            self._print_buf("echo: missing file name after redirect")
            return
        path = parts[redirect + 1]
        if not self._can_write(path, is_sudo):
            return
        try:
            with open(path, "a" if parts[redirect] == ">>" else "w", encoding="utf-8") as f:
                f.write(" ".join(parts[1:redirect]) + "\n")
        except OSError as e:
            self._print_buf(f"echo: {e}")

    def cmd_alias(self, parts, is_sudo):
        aliases = self.user_data.setdefault("aliases", {})
        if len(parts) >= 2 and "=" in parts[1]:
            name, target = parts[1].split("=", 1)
            target = (target + " " + " ".join(parts[2:])).strip().strip("\"'")
            if not re.fullmatch(r"[\w.\-]+", name) or not target:
                self._print_buf("Usage: alias name=command")
            elif name in ("alias", "unalias", "sudo", "su", "exit"):
                self._print_buf(f"alias: '{name}' cannot be redefined.")
            else:
                aliases[name] = target
                self.save_system()
                self._print_buf(f"Alias set: {name} -> {target}")
            return
        self._print_buf("Current Aliases:")
        for k, v in aliases.items():
            self._print_buf(f"  {k} = {v}")
        self._print_buf("Usage: alias name=command")

    def cmd_unalias(self, parts, is_sudo):
        aliases = self.user_data.setdefault("aliases", {})
        if len(parts) < 2:
            self._print_buf("Usage: unalias <name>")
        elif aliases.pop(parts[1], None) is None:
            self._print_buf(f"unalias: no such alias: {parts[1]}")
        else:
            self.save_system()
            self._print_buf(f"Alias removed: {parts[1]}")

    def cmd_autostart(self, parts, is_sudo):
        if len(parts) == 2 and parts[1].lower() == "clear":
            self.user_data["autostart"] = ""
            self.save_system()
            self._print_buf("Autostart cleared.")
        elif len(parts) > 1:
            self.user_data["autostart"] = " ".join(parts[1:])
            self.save_system()
            self._print_buf(f"Autostart set to: {self.user_data['autostart']}")
        else:
            self._print_buf(f"Current autostart: {self.user_data.get('autostart') or 'None'}")
            self._print_buf("Usage: autostart <command>  (or 'autostart clear' to remove)")

    def cmd_script(self, parts, is_sudo):
        if len(parts) < 2:
            self._print_buf("Usage: run <script.dsh>")
            return
        path = parts[1]
        if parts[0].lower() == "run" and not path.endswith(".dsh"):
            path += ".dsh"
        if not os.path.isfile(path):
            self._print_buf(f"File not found: {path}")
            return
        if self.script_depth >= 5:
            self._print_buf("Script nesting is too deep (limit 5).")
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                lines = f.readlines()
        except (OSError, UnicodeDecodeError) as e:
            self._print_buf(f"Cannot read script: {e}")
            return
        self.script_depth += 1
        try:
            with self._app("Runner"):
                for line in lines:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    self._print_buf(f"> {line}")
                    self.execute_command(line, is_sudo=is_sudo)
                    if self.current_state != "os":  # the script logged out / shut down
                        break
                    self.render_desktop()
                    time.sleep(0.4)
        finally:
            self.script_depth -= 1

    def cmd_kill(self, parts, is_sudo):
        if len(parts) > 1:
            self.run_kill(parts[1], is_sudo)
        else:
            self._print_buf("Usage: kill <pid>")

    def cmd_wget(self, parts, is_sudo):
        if len(parts) > 1:
            self.run_wget(parts[1])
        else:
            self._print_buf("Usage: wget <url>")

    def cmd_ssh(self, parts, is_sudo):
        if len(parts) > 1:
            self.run_ssh(parts[1])
        else:
            self._print_buf("Usage: ssh <user@ip>")

    # ------------------------------------------------------------------
    # Command processor
    # ------------------------------------------------------------------
    def _dispatch(self, parts, is_sudo=False):
        aliases = self.user_data.get("aliases", {})
        if parts[0] in aliases:
            try:
                parts = split_command(aliases[parts[0]]) + parts[1:]
            except ValueError as e:
                self._print_buf(f"Syntax error in alias: {e}")
                return
            if not parts:
                return
        handler = self.commands.get(parts[0].lower())
        if handler is None:
            self._print_unknown(parts[0].lower())
            return
        handler(parts, is_sudo)

    def execute_command(self, cmd_str, is_sudo=False):
        try:
            parts = split_command(cmd_str)
        except ValueError as e:
            self._print_buf(f"Syntax error: {e}")
            return
        if parts:
            self._dispatch(parts, is_sudo)

    # ------------------------------------------------------------------
    # Desktop & main loop
    # ------------------------------------------------------------------
    def _bg(self):
        return WALLPAPERS.get(self.user_data.get("wallpaper", "black"), "\033[40m")

    def render_desktop(self):
        self._clear_screen()
        cols, _ = self._screen_size()
        bg, fg = self._bg(), self.theme_prefix

        print(f"{bg}{fg}{'═' * cols}{RESET}")
        print(f"{bg}{fg}{f' ❖ DiOS {self.version} ❖ '.center(cols)}{RESET}")
        print(f"{bg}{fg}{'═' * cols}{RESET}")

        avail = self._avail_rows()
        wrapped = []
        for line in self.screen_buffer:
            wrapped.extend(wrap_ansi(line, cols - 1))
        wrapped = wrapped[-avail:]
        for line in wrapped:
            print(f"{bg}{line}\033[K{RESET}")
        for _ in range(avail - len(wrapped)):
            print(f"{bg}{' ' * cols}{RESET}")

        notif = f" | {self.notification[0]}" if self.notification and time.time() - self.notification[1] < 4 else ""
        active = f" [{self.active_app}] " if self.active_app else ""
        unread = sum(1 for m in self.user_data.get("inbox", []) if not m.get("read"))
        mail = f"[mail({unread})]" if unread else "[mail]"
        left = f" ❖ [menu] | [settings] | [files] | {mail}{active}{notif} "
        right = f"[BAT {self.battery}%] [{datetime.now().strftime('%H:%M')}] "
        inner = cols - 2
        bar = left.ljust(inner - len(right))[:inner - len(right)] + right
        tb = THEMES.get(self.user_data.get("taskbar_color", "neon"), "")

        print(f"{bg}{tb}█{'▀' * (cols - 2)}█{RESET}")
        print(f"{bg}{tb}█{bar}█{RESET}")

    def _random_mail(self):
        if random.random() >= 0.05:
            return
        if random.random() < 0.3:
            self._send_mail(self.user_data, "System", "Daily Bonus!",
                            "Here is your daily bonus of 15 Diamond Coins.", reward=15, claimed=False)
            self.set_notify("📧 New Mail: Daily Bonus!")
        else:
            self._send_mail(self.user_data, "Unknown", "Buy cheap RAM!",
                            "Download more RAM for free!\n(Fake spam message. Please delete.)")
            self.set_notify("📧 New Mail received")

    def _drain_battery(self):
        if self.battery > 0 and random.random() < 0.25:
            self.battery -= 1
            if self.battery in (20, 10, 5) and self.battery not in self._battery_warned:
                self._battery_warned.add(self.battery)
                self.set_notify(f"🔋 Low battery: {self.battery}% - type 'charge'")

    def _expand_history(self, text):
        """!! repeats the last command, !N repeats command number N."""
        if text == "!!":
            return self.command_history[-1] if self.command_history else None
        if text[1:].isdigit() and 1 <= int(text[1:]) <= len(self.command_history):
            return self.command_history[int(text[1:]) - 1]
        return None

    def _run_autostart(self):
        command = self.user_data.get("autostart")
        if command:
            self.set_notify(f"Autostarting: {command}")
            try:
                self.execute_command(command)
            except Exception as exc:  # an autostart error must never block the login
                self._print_buf(f"Autostart failed: {type(exc).__name__}: {exc}")

    def run_os_loop(self):
        self.screen_buffer.append(f"Welcome to DiOS {self.version}. Type 'help' or 'menu'.")
        self.save_system()
        self._run_autostart()

        while self.current_state == "os":
            self.render_desktop()
            user_display = (f"{THEMES['warning']}root" if self.current_user == "root"
                            else f"{THEMES['cyber']}{self.current_user}")
            symbol = "#" if self.current_user == "root" else ">"
            bg = self._bg()
            try:
                cmd_str = input(self._rl(f"{bg}{user_display}@dios {symbol} {RESET}{bg}")).strip()
            except KeyboardInterrupt:
                sys.stdout.write(RESET + "\n")
                continue
            except EOFError:  # input stream closed: power off instead of spinning forever
                self.current_state = "power_off"
                break
            sys.stdout.write(RESET)

            self._drain_battery()
            self._random_mail()
            if not cmd_str:
                continue

            if cmd_str.startswith("!"):
                expanded = self._expand_history(cmd_str)
                if expanded is None:
                    self._print_buf(f"history: event not found: {cmd_str}")
                    continue
                cmd_str = expanded

            if not self.command_history or self.command_history[-1] != cmd_str:
                self.command_history.append(cmd_str)
                del self.command_history[:-200]
            self._print_buf(f"{self.current_user} {symbol} {cmd_str}")

            try:
                self.execute_command(cmd_str)
            except KeyboardInterrupt:
                self._print_buf("^C (interrupted)")
            except Exception as exc:  # one broken command must not crash the whole OS
                self._print_buf(f"{THEMES['warning']}[!] Command failed: {type(exc).__name__}: {exc}")
                self._log(f"command error: {type(exc).__name__}: {exc} ({cmd_str})")
            self.active_app = None

            self._bank_tick()
            self.save_system()

            if self.battery == 0:
                self._clear_screen()
                print("\n[!] BATTERY DEPLETED. SYSTEM SHUTTING DOWN...")
                time.sleep(2)
                self.current_state = "power_off"
                break

    # ------------------------------------------------------------------
    # Main system controller
    # ------------------------------------------------------------------
    def run(self):
        while self.power_on:
            state = self.current_state
            if state == "boot":
                self.boot_sequence(target_state="os_login")
            elif state == "bios":
                self.run_bios()
            elif state == "os_login":
                if not self.load_system():
                    self.current_state = "install_step_1"
                elif self.login():
                    self.current_state = "os"
            elif state == "install_step_1":
                self.run_install_step_1()
            elif state == "install_reboot_1":
                self.boot_sequence(target_state="install_step_3", skip_bios=True)
            elif state == "install_step_3":
                self.run_install_step_3()
            elif state == "install_reboot_2":
                self.boot_sequence(target_state="install_step_4", skip_bios=True)
            elif state == "install_step_4":
                self.run_install_step_4()
            elif state == "install_reboot_3":
                self.boot_sequence(target_state="install_register", skip_bios=True)
            elif state == "install_register":
                self.run_install_register()
            elif state == "os":
                self.display_boot_banner()
                self.run_os_loop()
            elif state == "shutdown_to_admin":
                self.shutdown_sequence(target_state="boot_to_admin")
            elif state == "boot_to_admin":
                self.boot_sequence(target_state="admin")
            elif state == "admin":
                self.run_admin_panel()
            elif state == "boot_med_os":
                self.boot_med_os_sequence()
            elif state == "med_os":
                self.run_med_os_loop()
            elif state == "boot_edu_os":
                self.boot_edu_os_sequence()
            elif state == "edu_os":
                self.run_edu_os_loop()
            elif state == "shutdown_to_os":
                self.shutdown_sequence(target_state="boot")
            elif state == "power_off":
                self.shutdown_sequence(target_state="halt")
                self.power_on = False
            else:  # unknown state: recover by rebooting instead of spinning forever
                self.current_state = "boot"


if __name__ == "__main__":
    dios = None
    try:
        dios = DiOS()
        dios.run()
    except KeyboardInterrupt:
        print("\n[Interrupted]")
    except Exception as e:
        import traceback

        traceback.print_exc()
        print(f"CRITICAL ERROR: {type(e).__name__}: {e}")
    finally:
        if dios is not None:
            dios.save_system()
        print("\n[System safely powered down]")
