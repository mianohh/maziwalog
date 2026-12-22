# Brand sources

Vector originals for the raster assets MaziwaLog actually ships from
`public/`. They live here, outside `public/`, so Vite never copies them into
the build: an unreferenced file in `public/` would be deployed on every push.

| Source | Shipped as |
|--------|-----------|
| `logo-mark.svg` | `public/logo-mark.png` (app/loading mark) |
| `logo-lockup.svg` | exported on demand; the live lockup is JSX + `logo-mark.png` |
| `logo-mark-dark.svg` | dark-surface variant of the mark |
| `favicon.svg` | `public/favicon.png` |
| `share-card.svg` | `public/share-card.png` (`og:image`) |

Re-export a PNG at 2x the largest size it is rendered at (the mark is shown
at 32-50 CSS px, so 128 px is enough) and keep the file under ~10 KB.
