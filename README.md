# Gustavo Martinez — 35mm Contact Sheet Portfolio & Monograph About

A static photography portfolio featuring an interactive **35mm darkroom contact sheet light table** for work, paired with an **alternating 3-photo monograph About page**.

Built with zero-dependency ES6 modules and CSS Custom Properties. 100% static and hosted on **GitHub Pages** (`gustavomartinez.work`).

---

## Architecture & Pages

```
PhotographyPortfolio/
├── index.html                        # 35mm Contact Sheet Darkroom Light Table (Work)
├── about.html                        # Dedicated About Page (3-Photo Alternating Layout)
├── about/index.html                  # Clean URL support (/about)
├── css/
│   ├── style.css                     # Darkroom tokens, grain canvas, header & footer
│   ├── contact-sheet.css             # 35mm film strips, sprocket holes & hover HUD
│   ├── about.css                     # 3-photo alternating monograph layout
│   └── loupe.css                     # 2.5x optical loupe magnifier & lightbox modal
├── js/
│   ├── data.js                       # Photography series & frame definitions
│   ├── app.js                        # App controller, loupe, lightbox & shortcuts
│   ├── contact-sheet.js              # Backlit 35mm film strip renderer
│   ├── loupe.js                      # 2.5x optical inspection loupe
│   └── lightbox.js                   # Fullscreen darkroom lightbox modal
├── assets/
│   ├── photos/                       # Full web-optimized photographs (1920–2048px)
│   └── thumbnails/                   # Contact sheet thumbnails (800px)
├── scripts/
│   ├── process_photos.py             # Image optimizer & thumbnail generator CLI/picker
│   ├── Process Photos.command        # macOS double-click Finder launcher
│   └── test_process_photos.py        # Unit tests
├── .github/workflows/deploy.yml      # GitHub Pages deployment
├── CNAME                             # Custom domain (gustavomartinez.work)
└── README.md
```

---

## Keyboard Shortcuts

| Key | Action |
|-----|--------|
| `[L]` | Toggle **Optical Loupe Magnifier** on/off |
| `[←]` / `[→]` | Previous / Next frame in Lightbox |
| `[ESC]` | Close Lightbox modal |

---

## Photo Optimizer & Thumbnail Tool

Prepare new photographs for the site without modifying your original files:

- **Full web images**: `2048px` long edge, progressive JPEG (`quality=85`), auto-oriented from EXIF, ICC profile preserved
- **Contact sheet thumbnails**: `800px` long edge, progressive JPEG (`quality=80`)
- **Output location**: Saved as copies into `processed_output/photos/` and `processed_output/thumbnails/` (git-ignored) so you can review and move them into `assets/` manually.

### Ways to Run
1. **macOS Finder Picker (double-click)**: Double-click `scripts/Process Photos.command` in Finder to pick images, enter an optional project folder name, and automatically open `processed_output/`.
2. **Interactive Terminal**:
   ```bash
   python3 scripts/process_photos.py
   ```
3. **CLI with files or folders**:
   ```bash
   python3 scripts/process_photos.py ~/Pictures/my_exports/ --project japan
   ```
