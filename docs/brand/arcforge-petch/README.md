# Arcforge Petch

The Arc Forge word-mark face. It is Chakra Petch with the angled corners re-cut from 45° to 57°, the angle of the F bar ends in the Arc Forge logo.

| What | Where |
|---|---|
| Desktop font files (TTF, 10 styles: Light, Regular, Medium, SemiBold, Bold, each with Italic) | this folder |
| Web font files (WOFF2) and `@font-face` rules | `ui/public/fonts/arcforge-petch-*.woff2`, `ui/public/fonts/arcforge-petch.css` |
| Licence (SIL Open Font License 1.1) | `OFL.txt` here and `ui/public/fonts/arcforge-petch-OFL.txt` |
| Build script | `build.py` |
| Before and after (red = old 45° corner) | `overlay.png`, `specimen.png` |

## Rules

- The OFL lets us change and ship the font. A changed font must not use the original name, so this one is "Arcforge Petch". Keep `OFL.txt` with the files.
- Hinting is removed, because the points moved. At very small sizes on Windows, text can look a little softer.
- The console does not use the face yet. To use it, link `fonts/arcforge-petch.css` and set `font-family: "Arcforge Petch"`.

## Rebuild

```sh
pip install fonttools brotli
# get ChakraPetch-*.ttf from https://github.com/google/fonts/tree/main/ofl/chakrapetch into src/
python3 build.py src/ out/
```
