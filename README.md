# GOGGINS MOCKUP BOT

Automazione completa per generare mockup t-shirt professionali da qualsiasi design PNG.

**Pipeline:** Design PNG → Rimozione sfondo (AI) → Analisi colori automatica → Mockup via Printful API → Viewer interattivo

![Demo](examples/goggins_collection/03_mockups/black/design3_suffering_black_front_model.png)

---

## Quick Start: Guarda gli esempi

Non serve installare nulla per vedere i mockup! Basta un server locale:

```bash
cd GOGGINS-MOCKUP-BOT
python3 -m http.server 8080
```

Apri nel browser: **http://localhost:8080/viewer/**

Il viewer ti permette di:
- Trascinare per ruotare la t-shirt (front, left, back, right)
- Switchare tra 3 design
- Cambiare colore della t-shirt
- Vedere mockup in 3 stili: indossata, ghost, flat

---

## Come funziona il pipeline

### Requisiti

```bash
pip install requests Pillow rembg
```

- **rembg**: rimozione sfondo con AI (usa il modello u2net, si scarica al primo utilizzo ~170MB)
- **Pillow**: analisi colori del design
- **requests**: comunicazione con Printful API

### Setup

1. Copia `config.example.json` → `config.json`
2. Inserisci il tuo **Printful API token** e **Store ID**:

```json
{
  "printful_token": "IL_TUO_TOKEN",
  "store_id": "IL_TUO_STORE_ID"
}
```

Per ottenere il token:
- Vai su [Printful Dashboard](https://www.printful.com/dashboard)
- Settings → API → Create Token

### Uso

```bash
# Un design, colori scelti automaticamente dall'AI
python3 pipeline.py --files design.png --batch "mia_collezione"

# Piu design insieme
python3 pipeline.py --files design1.png design2.png design3.png --batch "collezione_v2"

# Forzare colori specifici
python3 pipeline.py --files design.png --batch "test" --colors "White,Black,Agave"
```

### Cosa succede quando lanci il pipeline

1. **Copia** il design originale in `output/{batch}/01_exports/`
2. **Rimuove lo sfondo** con AI (rembg) → salva in `output/{batch}/02_transparent/`
3. **Analizza i colori** del design:
   - Design scuro? → Sceglie maglie chiare (White, Agave, Vintage Gold)
   - Design chiaro? → Sceglie maglie scure (Black, Charcoal, Brick Red)
   - Design misto? → Prova tutti i colori
4. **Carica** il design su hosting temporaneo
5. **Genera mockup** via Printful API (6 viste per ogni colore):
   - Indossata su modello (front)
   - Ghost: left, right, back
   - Flat: front, back

---

## Colori disponibili

| Colore | Hex | Tipo |
|--------|-----|------|
| Black | `#151515` | Scuro |
| Charcoal Heather | `#343235` | Scuro |
| Brick Red | `#8f242e` | Scuro |
| Carbon Grey | `#8e8b8e` | Medio |
| Agave | `#C0D7D2` | Chiaro |
| Vintage Gold | `#ffce88` | Chiaro |
| White | `#ffffff` | Chiaro |

Il prodotto e: **Cotton Heritage MC1086 Premium Heavyweight Tee**

---

## Struttura output

```
output/{batch_name}/
├── 01_exports/          # Design originali
├── 02_transparent/      # Design senza sfondo
├── 03_mockups/
│   ├── black/
│   │   ├── design_black_front_model.png   # Su modello
│   │   ├── design_black_ghost_left.png    # Vista laterale sx
│   │   ├── design_black_ghost_right.png   # Vista laterale dx
│   │   ├── design_black_ghost_back.png    # Vista posteriore
│   │   ├── design_black_flat_front.png    # Distesa fronte
│   │   └── design_black_flat_back.png     # Distesa retro
│   ├── white/
│   └── ...
└── manifest.json
```

---

## Struttura del progetto

```
GOGGINS-MOCKUP-BOT/
├── README.md              # Questo file
├── pipeline.py            # Script di automazione
├── config.example.json    # Template configurazione
├── viewer/
│   └── index.html         # Viewer interattivo
└── examples/              # Mockup di esempio gia generati
    ├── goggins_test/      # Design: Carry the Boats
    └── goggins_collection/# Design: Stay Hard, Suffering
```

---

## Note

- **Rate limits**: Printful API ha un limite. Lo script aspetta automaticamente 30s tra un task e l'altro
- **Tempo**: Circa 2-3 minuti per design per colore (upload + generazione + download)
- **Costo**: L'API Printful e gratuita. Paghi solo quando ordini le maglie
- **Hosting temp**: I design vengono caricati temporaneamente su tmpfiles.org per dare a Printful un URL pubblico

---

## Credits

Creato con Claude AI + Printful API + rembg
