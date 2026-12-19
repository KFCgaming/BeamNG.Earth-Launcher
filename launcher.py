import os
import sys
import time
import hashlib
import platform
import subprocess
import requests
from colorama import Fore, init

#VIBECODED VERSION

init(autoreset=True)

REPO = "TecnaGamer/BeamNG.Earth"
# /releases/latest ignore les prereleases (beta) : on lit la liste et on prend la plus recente non brouillon
API_RELEASES = f"https://api.github.com/repos/{REPO}/releases?per_page=10"
HEADERS = {
    "Accept": "application/vnd.github+json",
    "User-Agent": "BeamNG.Earth-launcher",
}
TIMEOUT = 30

if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

INFO_PATH = os.path.join(BASE_DIR, "info.txt")


def detect_os():
    system = platform.system()
    if system == "Windows":
        return "windows"
    if system == "Darwin":
        return "macos"
    if system == "Linux":
        return "linux"  # Steam Deck inclus (mode Bureau)
    return "unknown"


def pick_asset(assets, osname):
    """Choisit le bon fichier : .exe (Windows) ou .AppImage (Linux).
    Le zip BeamMP et les archives source sont ignores."""
    app_assets = [
        a for a in assets
        if "beamng.earth" in a["name"].lower() and "beammp" not in a["name"].lower()
    ]
    if osname == "windows":
        matches = [a for a in app_assets if a["name"].lower().endswith(".exe")]
    elif osname == "linux":
        matches = [a for a in app_assets if a["name"].lower().endswith(".appimage")]
    else:
        return None
    return matches[0] if matches else None


def get_latest_release():
    response = requests.get(API_RELEASES, headers=HEADERS, timeout=TIMEOUT)
    response.raise_for_status()
    releases = [r for r in response.json() if not r.get("draft")]
    if not releases:
        raise RuntimeError("Aucune release trouvée sur GitHub.")
    return releases[0]


def read_local_info():
    if not os.path.exists(INFO_PATH):
        return None
    with open(INFO_PATH, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f.readlines()]
    lines += [""] * (3 - len(lines))
    return {"tag": lines[0], "date": lines[1], "asset": lines[2]}


def write_local_info(tag, date, asset):
    with open(INFO_PATH, "w", encoding="utf-8") as f:
        f.write(f"{tag}\n{date}\n{asset}\n")


def download(url, dest, expected_digest=None):
    tmp = dest + ".part"
    sha = hashlib.sha256()
    with requests.get(url, headers={"User-Agent": HEADERS["User-Agent"]},
                      stream=True, timeout=TIMEOUT) as response:
        response.raise_for_status()
        total = int(response.headers.get("content-length", 0))
        done = 0
        with open(tmp, "wb") as f:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    f.write(chunk)
                    sha.update(chunk)
                    done += len(chunk)
                    if total:
                        print(f"\r{Fore.LIGHTYELLOW_EX}Téléchargement : {done * 100 // total}%",
                              end="", flush=True)
    print()

    if expected_digest and expected_digest.startswith("sha256:"):
        if sha.hexdigest() != expected_digest.split(":", 1)[1]:
            os.remove(tmp)
            raise RuntimeError("Empreinte SHA-256 incorrecte : téléchargement annulé.")

    os.replace(tmp, dest)


def launch(app_path, osname):
    print(Fore.CYAN + f"Lancement de {os.path.basename(app_path)}...")
    if osname == "windows":
        os.startfile(app_path)
    else:
        subprocess.Popen([app_path], cwd=BASE_DIR, start_new_session=True)


def update_and_launch():
    osname = detect_os()
    if osname == "macos":
        print(Fore.LIGHTRED_EX + "Aucun build macOS n'est publié dans cette release.")
        return
    if osname == "unknown":
        print(Fore.LIGHTRED_EX + "Système non reconnu.")
        return

    release = get_latest_release()
    tag = release["tag_name"]
    date = release["published_at"]
    asset = pick_asset(release.get("assets", []), osname)
    if asset is None:
        print(Fore.LIGHTRED_EX + f"Aucun fichier pour {osname} dans la release {tag}.")
        return

    name = asset["name"]
    url = asset["browser_download_url"]
    digest = asset.get("digest")
    app_path = os.path.join(BASE_DIR, name)

    local = read_local_info()
    up_to_date = (
        local is not None
        and local["tag"] == tag
        and local["asset"] == name
        and os.path.exists(app_path)
    )

    if up_to_date:
        print(Fore.LIGHTGREEN_EX + f"Déjà à jour : {tag}")
    else:
        if local:
            print(Fore.LIGHTYELLOW_EX + f"Version locale : {local['tag']} | Dernière : {tag}")
        else:
            print(Fore.LIGHTYELLOW_EX + f"Première installation : {tag}")
        print(Fore.LIGHTYELLOW_EX + f"Téléchargement de {name}...")
        download(url, app_path, digest)

        # Supprime l'ancien fichier d'application s'il a changé de nom
        if local and local["asset"] and local["asset"] != name:
            old_path = os.path.join(BASE_DIR, local["asset"])
            if os.path.exists(old_path):
                try:
                    os.remove(old_path)
                except OSError:
                    pass

        write_local_info(tag, date, name)
        print(Fore.LIGHTGREEN_EX + "Mise à jour installée.")

    if osname == "linux":
        os.chmod(app_path, os.stat(app_path).st_mode | 0o111)

    launch(app_path, osname)
    time.sleep(4)


if __name__ == "__main__":
    print(Fore.LIGHTRED_EX + "=== BeamNG.Earth Launcher ===\n")
    try:
        update_and_launch()
    except requests.RequestException as e:
        print(Fore.LIGHTRED_EX + f"Erreur réseau : {e}")
    except Exception as e:
        print(Fore.LIGHTRED_EX + f"Erreur : {e}")
    if os.name == "nt":
        input("\nAppuyez sur Entrée pour quitter...")
