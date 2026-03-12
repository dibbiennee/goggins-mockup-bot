#!/usr/bin/env python3
"""
T-Shirt Pipeline: Canva → rembg → Printful → Mockup
Automatizza la creazione di mockup t-shirt con color matching intelligente.

Uso:
  python3 pipeline.py --files design1.png design2.png --batch "goggins_v2"
  python3 pipeline.py --files design1.png --batch "test" --colors "White,Black"
"""

import argparse
import json
import os
import sys
import time
import subprocess
from pathlib import Path
from io import BytesIO

import requests
from PIL import Image
from rembg import remove


# --- CONFIGURAZIONE ---

SCRIPT_DIR = Path(__file__).parent
CONFIG_PATH = SCRIPT_DIR / "config.json"

def load_config():
    with open(CONFIG_PATH) as f:
        return json.load(f)


# --- COLOR MATCHING INTELLIGENTE ---

def analyze_design_colors(image_path):
    """
    Analizza i colori dominanti del design (ignorando pixel trasparenti).
    Ritorna: brightness media (0=nero, 255=bianco), colori dominanti, suggerimento.
    """
    img = Image.open(image_path).convert("RGBA")
    pixels = list(img.getdata())

    # Filtra solo pixel non trasparenti (alpha > 50)
    opaque_pixels = [(r, g, b) for r, g, b, a in pixels if a > 50]

    if not opaque_pixels:
        return {"brightness": 128, "suggestion": "medium", "detail": "Nessun pixel opaco trovato"}

    # Calcola luminanza media (formula percettiva)
    total_lum = 0
    dark_count = 0
    light_count = 0
    for r, g, b in opaque_pixels:
        lum = 0.299 * r + 0.587 * g + 0.114 * b
        total_lum += lum
        if lum < 80:
            dark_count += 1
        elif lum > 175:
            light_count += 1

    avg_brightness = total_lum / len(opaque_pixels)
    dark_ratio = dark_count / len(opaque_pixels)
    light_ratio = light_count / len(opaque_pixels)

    # Decidi il tipo di design
    if dark_ratio > 0.5:
        suggestion = "light"
        detail = f"Design SCURO (brightness media: {avg_brightness:.0f}, {dark_ratio:.0%} pixel scuri) → servono maglie CHIARE"
    elif light_ratio > 0.5:
        suggestion = "dark"
        detail = f"Design CHIARO (brightness media: {avg_brightness:.0f}, {light_ratio:.0%} pixel chiari) → servono maglie SCURE"
    elif avg_brightness < 100:
        suggestion = "light"
        detail = f"Design tendenzialmente scuro (brightness: {avg_brightness:.0f}) → maglie CHIARE"
    elif avg_brightness > 155:
        suggestion = "dark"
        detail = f"Design tendenzialmente chiaro (brightness: {avg_brightness:.0f}) → maglie SCURE"
    else:
        suggestion = "both"
        detail = f"Design misto (brightness: {avg_brightness:.0f}) → funziona su maglie chiare E scure"

    return {
        "brightness": avg_brightness,
        "dark_ratio": dark_ratio,
        "light_ratio": light_ratio,
        "suggestion": suggestion,
        "detail": detail
    }


def pick_tshirt_colors(analysis, available_colors):
    """
    Sceglie i colori della t-shirt in base all'analisi del design.
    Ritorna lista di (color_name, variant_id).
    """
    suggestion = analysis["suggestion"]
    picks = []

    if suggestion == "light":
        # Design scuro → maglie chiare
        for name, info in available_colors.items():
            if info["brightness"] == "light":
                picks.append((name, info["variant_id"]))
    elif suggestion == "dark":
        # Design chiaro → maglie scure
        for name, info in available_colors.items():
            if info["brightness"] == "dark":
                picks.append((name, info["variant_id"]))
    else:
        # Design misto → una chiara e una scura
        for name, info in available_colors.items():
            if info["brightness"] in ("light", "dark"):
                picks.append((name, info["variant_id"]))

    return picks


# --- BACKGROUND REMOVAL ---

def remove_background(input_path, output_path):
    """Rimuove lo sfondo con rembg, salva PNG trasparente."""
    print(f"  Rimozione sfondo: {Path(input_path).name}...")
    with open(input_path, "rb") as f:
        input_data = f.read()

    output_data = remove(input_data)

    with open(output_path, "wb") as f:
        f.write(output_data)

    img = Image.open(output_path)
    assert img.mode == "RGBA", f"Output non trasparente: {img.mode}"
    print(f"  OK → {img.size[0]}x{img.size[1]} RGBA ({Path(output_path).stat().st_size // 1024}KB)")
    return output_path


# --- FILE HOSTING TEMPORANEO ---

def upload_to_tmpfiles(file_path):
    """Carica su tmpfiles.org, ritorna URL diretto."""
    print(f"  Upload: {Path(file_path).name}...")
    with open(file_path, "rb") as f:
        resp = requests.post("https://tmpfiles.org/api/v1/upload", files={"file": f})

    if resp.status_code != 200:
        raise Exception(f"Upload fallito: HTTP {resp.status_code}")

    data = resp.json()
    if data.get("status") != "success":
        raise Exception(f"Upload fallito: {data}")

    # Converti URL in URL diretto (aggiungi /dl/)
    url = data["data"]["url"]
    direct_url = url.replace("tmpfiles.org/", "tmpfiles.org/dl/")
    print(f"  OK → {direct_url}")
    return direct_url


# --- PRINTFUL MOCKUP ---

def create_mockup_task(config, image_url, variant_ids):
    """Crea un task mockup su Printful."""
    headers = {
        "Authorization": f"Bearer {config['printful_token']}",
        "X-PF-Store-Id": config["store_id"],
        "Content-Type": "application/json"
    }

    payload = {
        "variant_ids": variant_ids,
        "files": [{
            "placement": "front",
            "image_url": image_url,
            "position": config["print_position"]
        }]
    }

    resp = requests.post(
        f"https://api.printful.com/mockup-generator/create-task/{config['product_id']}",
        headers=headers,
        json=payload
    )

    data = resp.json()
    if data.get("code") == 429:
        wait = config["rate_limit_delay"] + 10
        print(f"  Rate limit! Aspetto {wait}s...")
        time.sleep(wait)
        return create_mockup_task(config, image_url, variant_ids)

    if data.get("code") != 200:
        raise Exception(f"Errore Printful: {data}")

    task_key = data["result"]["task_key"]
    print(f"  Task creato: {task_key}")
    return task_key


def poll_mockup_task(config, task_key):
    """Aspetta che il mockup sia pronto."""
    headers = {
        "Authorization": f"Bearer {config['printful_token']}",
        "X-PF-Store-Id": config["store_id"]
    }

    for attempt in range(config["task_poll_max_attempts"]):
        time.sleep(config["task_poll_interval"])
        resp = requests.get(
            f"https://api.printful.com/mockup-generator/task?task_key={task_key}",
            headers=headers
        )
        data = resp.json()
        status = data["result"]["status"]

        if status == "completed":
            print(f"  Mockup completato!")
            return data["result"]
        elif status == "failed":
            raise Exception(f"Mockup fallito: {data}")
        else:
            print(f"  Polling ({attempt+1}/{config['task_poll_max_attempts']})... status: {status}")

    raise Exception(f"Timeout: mockup non completato dopo {config['task_poll_max_attempts']} tentativi")


def download_mockups(mockup_result, output_dir, design_name, color_name):
    """Scarica tutti i mockup generati."""
    downloaded = []
    color_slug = color_name.lower().replace(" ", "_")

    for mockup in mockup_result["mockups"]:
        # Mockup principale (su modello)
        filename = f"{design_name}_{color_slug}_front_model.png"
        filepath = output_dir / filename
        resp = requests.get(mockup["mockup_url"])
        filepath.write_bytes(resp.content)
        downloaded.append(str(filepath))
        print(f"    {filename} ({len(resp.content)//1024}KB)")

        # Viste extra (flat, ghost, etc.)
        for extra in mockup.get("extra", []):
            group = extra["option_group"].lower()
            option = extra["option"].lower()
            filename = f"{design_name}_{color_slug}_{group}_{option}.png"
            filepath = output_dir / filename
            resp = requests.get(extra["url"])
            filepath.write_bytes(resp.content)
            downloaded.append(str(filepath))
            print(f"    {filename} ({len(resp.content)//1024}KB)")

    return downloaded


# --- PIPELINE PRINCIPALE ---

def run_pipeline(files, batch_name, force_colors=None):
    """Esegue il pipeline completo per una lista di file."""
    config = load_config()

    # Crea struttura cartelle
    batch_dir = SCRIPT_DIR / "output" / batch_name
    exports_dir = batch_dir / "01_exports"
    transparent_dir = batch_dir / "02_transparent"
    mockups_dir = batch_dir / "03_mockups"

    for d in [exports_dir, transparent_dir, mockups_dir]:
        d.mkdir(parents=True, exist_ok=True)

    manifest = {
        "batch": batch_name,
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "product": config["product_name"],
        "designs": []
    }

    for file_path in files:
        file_path = Path(file_path).resolve()
        design_name = file_path.stem
        print(f"\n{'='*60}")
        print(f"DESIGN: {design_name}")
        print(f"{'='*60}")

        design_info = {"name": design_name, "source": str(file_path), "mockups": []}

        # Step 1: Copia originale
        import shutil
        export_path = exports_dir / file_path.name
        shutil.copy2(file_path, export_path)
        print(f"\n[1/5] Originale copiato")

        # Step 2: Rimuovi sfondo
        print(f"\n[2/5] Rimozione sfondo con rembg...")
        transparent_path = transparent_dir / file_path.name
        remove_background(str(export_path), str(transparent_path))

        # Step 3: Analisi colori + scelta maglie
        print(f"\n[3/5] Analisi colori design...")
        analysis = analyze_design_colors(str(transparent_path))
        print(f"  {analysis['detail']}")

        if force_colors:
            # Colori forzati dall'utente
            color_picks = []
            for c in force_colors:
                if c in config["available_colors"]:
                    color_picks.append((c, config["available_colors"][c]["variant_id"]))
            print(f"  Colori forzati: {[c[0] for c in color_picks]}")
        else:
            color_picks = pick_tshirt_colors(analysis, config["available_colors"])
            print(f"  Colori scelti automaticamente: {[c[0] for c in color_picks]}")

        design_info["color_analysis"] = analysis["detail"]
        design_info["colors_picked"] = [c[0] for c in color_picks]

        # Step 4: Upload per URL pubblica
        print(f"\n[4/5] Upload su hosting temporaneo...")
        public_url = upload_to_tmpfiles(str(transparent_path))

        # Step 5: Genera mockup per ogni colore
        print(f"\n[5/5] Generazione mockup Printful...")
        for i, (color_name, variant_id) in enumerate(color_picks):
            print(f"\n  --- {color_name} (variant {variant_id}) ---")

            # Rate limit tra i task
            if i > 0:
                delay = config["rate_limit_delay"]
                print(f"  Attendo {delay}s (rate limit)...")
                time.sleep(delay)

            # Crea task
            task_key = create_mockup_task(config, public_url, [variant_id])

            # Aspetta completamento
            result = poll_mockup_task(config, task_key)

            # Scarica mockup
            color_dir = mockups_dir / color_name.lower().replace(" ", "_")
            color_dir.mkdir(exist_ok=True)
            print(f"  Download mockup:")
            files_downloaded = download_mockups(result, color_dir, design_name, color_name)

            design_info["mockups"].append({
                "color": color_name,
                "variant_id": variant_id,
                "task_key": task_key,
                "files": files_downloaded
            })

        manifest["designs"].append(design_info)

    # Salva manifest
    manifest_path = batch_dir / "manifest.json"
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)

    # Riepilogo finale
    total_mockups = sum(len(m["files"]) for d in manifest["designs"] for m in d["mockups"])
    print(f"\n{'='*60}")
    print(f"PIPELINE COMPLETATO!")
    print(f"{'='*60}")
    print(f"Batch: {batch_name}")
    print(f"Design processati: {len(manifest['designs'])}")
    print(f"Mockup totali: {total_mockups}")
    print(f"Output: {batch_dir}")
    print(f"Manifest: {manifest_path}")

    return manifest


# --- CLI ---

def main():
    parser = argparse.ArgumentParser(description="T-Shirt Pipeline: Design → Mockup automatico")
    parser.add_argument("--files", nargs="+", required=True, help="File PNG dei design")
    parser.add_argument("--batch", required=True, help="Nome del batch (es. 'goggins_v2')")
    parser.add_argument("--colors", help="Colori forzati, separati da virgola (es. 'White,Black')")

    args = parser.parse_args()

    force_colors = None
    if args.colors:
        force_colors = [c.strip() for c in args.colors.split(",")]

    run_pipeline(args.files, args.batch, force_colors)


if __name__ == "__main__":
    main()
