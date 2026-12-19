import os
import sys
import time
import stat
import shutil
import platform
import subprocess
import requests
from colorama import Fore, init

#VIBECODED VERSION

init()  # Active les couleurs ANSI sous Windows

REPO = "TecnaGamer/BeamNG.Earth"
API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
USER_AGENT = "BeamNG.Earth-launcher"

HEADERS = {
    "Accept": "application/vnd.github+json",
    "User-Agent": USER_AGENT,
}
# Token facultatif (limite GitHub : 60 requêtes/heure sans token)
if os.environ.get("GITHUB_TOKEN"):
    HEADERS["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"

# Dossier du programme (fonctionne aussi une fois compilé avec PyInstaller)
if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

INFO_PATH = os.path.join(BASE_DIR, "info.txt")
MACOS_DIR = os.path.join(BASE_DIR, "macos_app")

# Fichiers attendus par OS : l'extension d'abord, puis le mot-clé dans le nom
OS_ASSET_RULES = {
    "windows": {"ext": (".exe", ".msi", ".zip"), "keywords": ("windows",)},
    "macos": {"ext": (".dmg", ".zip"), "keywords": ("macos", "mac", "osx", "darwin")},
    "linux": {"ext": (".appimage",), "keywords": ("linux",)},
}


# ---------------------------------------------------------------- OS

def detect_os():
    system = platform.system()
    if system == "Windows":
        return "windows"
    if system == "Darwin":
        return "macos"
    if system == "Linux":
        return "linux"
    raise RuntimeError(f"Système non pris en charge : {system}")


# ---------------------------------------------------------------- info.txt

def read_local_info():
    if not os.path.exists(INFO_PATH):
        return None
    with open(INFO_PATH, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f.readlines()]
    lines += [""] * (3 - len(lines))
    return {"tag": lines[0], "date": lines[1], "asset": lines[2]}


def write_local_info(tag, date, asset_name):
    with open(INFO_PATH, "w", encoding="utf-8") as f:
        f.write(f"{tag}\n{date}\n{asset_name}")


# ---------------------------------------------------------------- GitHub

def fetch_latest_release():
    # /releases/latest renvoie la dernière release stable (sans pré-release ni brouillon)
    response = requests.get(API_URL, headers=HEADERS, timeout=15)
    response.raise_for_status()
    return response.json()


def pick_asset(assets, os_name):
    rules = OS_ASSET_RULES[os_name]
    best, best_rank = None, None
    for asset in assets:
        name = asset["name"].lower()
        if not name.endswith(rules["ext"]):
            continue
        has_keyword = any(kw in name for kw in rules["keywords"])
        ext_rank = next(i for i, ext in enumerate(rules["ext"]) if name.endswith(ext))
        rank = (0 if has_keyword else 1, ext_rank)
        if best_rank is None or rank < best_rank:
            best, best_rank = asset, rank
    if best is None:
        raise RuntimeError(
            f"Aucun fichier compatible avec {os_name} dans la dernière release."
        )
    return best


def download_file(url, dest, expected_size=0):
    tmp_path = dest + ".part"
    with requests.get(url, headers={"User-Agent": USER_AGENT},
                      stream=True, timeout=60) as r:
        r.raise_for_status()
        total = int(r.headers.get("Content-Length") or expected_size or 0)
        done = 0
        with open(tmp_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=256 * 1024):
                if chunk:
                    f.write(chunk)
                    done += len(chunk)
                    if total:
                        print(f"\r  {done * 100 // total}%", end="", flush=True)
    print()
    os.replace(tmp_path, dest)  # Évite un fichier corrompu en cas d'interruption


# ---------------------------------------------------------------- installation

def resolve_app_path(os_name, asset_name):
    """Retourne le chemin de l'application à lancer, ou None si introuvable."""
    if os_name == "macos" and asset_name.lower().endswith(".zip"):
        if not os.path.isdir(MACOS_DIR):
            return None
        apps = [f for f in os.listdir(MACOS_DIR) if f.endswith(".app")]
        return os.path.join(MACOS_DIR, apps[0]) if apps else None
    return os.path.join(BASE_DIR, asset_name)


def is_installed(os_name, asset_name):
    path = resolve_app_path(os_name, asset_name)
    return path is not None and os.path.exists(path)


def download_and_install(asset, os_name):
    archive_path = os.path.join(BASE_DIR, asset["name"])
    print(Fore.LIGHTYELLOW_EX + f"Téléchargement de {asset['name']}...")
    download_file(asset["browser_download_url"], archive_path, asset.get("size", 0))

    if os_name == "linux":
        mode = os.stat(archive_path).st_mode
        os.chmod(archive_path, mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    elif os_name == "macos" and archive_path.lower().endswith(".zip"):
        # ditto conserve les permissions et la structure d'un .app
        shutil.rmtree(MACOS_DIR, ignore_errors=True)
        os.makedirs(MACOS_DIR)
        subprocess.run(["ditto", "-x", "-k", archive_path, MACOS_DIR], check=True)
        os.remove(archive_path)

    # Windows : le .exe est directement utilisable, rien à faire
    print(Fore.LIGHTGREEN_EX + "Installation terminée !\n")


# ---------------------------------------------------------------- lancement

def launch(os_name, asset_name):
    app_path = resolve_app_path(os_name, asset_name)
    if not app_path or not os.path.exists(app_path):
        print(Fore.LIGHTRED_EX + "Erreur : application introuvable après installation.")
        return

    print(Fore.CYAN + f"Lancement de {os.path.basename(app_path)}...")
    if os_name == "windows":
        os.startfile(app_path)
    elif os_name == "macos":
        subprocess.Popen(["open", app_path])
    else:
        subprocess.Popen([app_path])
    time.sleep(4)


# ---------------------------------------------------------------- logique principale

def main():
    os_name = detect_os()
    print(Fore.CYAN + f"Système détecté : {os_name}")
    local = read_local_info()

    try:
        release = fetch_latest_release()
    except requests.RequestException as e:
        print(Fore.LIGHTRED_EX + f"Impossible de contacter GitHub : {e}")
        if local and is_installed(os_name, local["asset"]):
            print(Fore.YELLOW + "Lancement de la version installée (hors ligne).")
            launch(os_name, local["asset"])
        else:
            print(Fore.LIGHTRED_EX + "Aucune version locale disponible.")
        return

    tag = release["tag_name"]
    asset = pick_asset(release["assets"], os_name)
    asset_name = asset["name"]

    up_to_date = (
        local is not None
        and local["tag"] == tag
        and local["asset"] == asset_name
        and is_installed(os_name, asset_name)
    )

    if up_to_date:
        print(Fore.LIGHTGREEN_EX + f"Version à jour : {tag}")
    else:
        local_tag = local["tag"] if local else "aucune"
        print(Fore.LIGHTYELLOW_EX + f"Mise à jour : {local_tag} -> {tag}")
        download_and_install(asset, os_name)
        # info.txt n'est écrit qu'après une installation réussie
        write_local_info(tag, release["published_at"], asset_name)

    launch(os_name, asset_name)


BANNER = """
█▄▄ █▀▀ ▄▀█ █▀▄▀█ ░ █▄░█ █▀▀   █▀▀ ▄▀█ █▀█ ▀█▀ █░█   █░░ ▄▀█ █░█ █▄░█ █▀▀ █░█ █▀▀ █▀█
█▄█ ██▄ █▀█ █░▀░█ ▄ █░▀█ █▄█   ██▄ █▀█ █▀▄ ░█░ █▀█   █▄▄ █▀█ █▄█ █░▀█ █▄▄ █▀█ ██▄ █▀▄

"""

if __name__ == "__main__":
    print(Fore.LIGHTRED_EX + BANNER)
    try:
        main()
    except Exception as e:
        print(Fore.LIGHTRED_EX + f"Erreur : {e}")
