# frontend

The marketing website: a Next.js static export that rebuilds `design/reference.html` pixel for pixel.

```bash
npm install && npx playwright install chromium
npm run dev        # http://localhost:3000
npm run build      # static export to out/
npm test           # visual diff, behaviour, Lighthouse accessibility (run after build)
```

Structure, fidelity rules, verification and the still-to-do list: [`docs/WEBSITE.md`](../docs/WEBSITE.md).
