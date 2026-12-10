# Novel Writers AI frontend

This document describes the Next.js workspace, its local startup, and the browser checks used in this repository.

## Table of contents

1. [Run locally](#run-locally)
2. [Check the frontend](#check-the-frontend)
3. [Framework references](#framework-references)
4. [Related documents](#related-documents)

## Run locally

1. Start the backend from the repository root using the [main setup guide](../../README.md#running-the-application).
2. From the repository root, install the locked frontend dependencies and start the development server.

   ```bash
   npm --prefix apps/frontend ci
   npm --prefix apps/frontend run dev
   ```

3. Open [the local workspace](http://localhost:3000). The proxy targets `http://127.0.0.1:8000` unless `API_INTERNAL_URL` is set. Set that variable before building the production frontend.

The browser entry point is [page.tsx](src/app/page.tsx). The components under [src/components](src/components) provide the manuscript workspace, settings, Story Bible, and activity panel.

## Check the frontend

```bash
npm --prefix apps/frontend run lint
npm --prefix apps/frontend run build
npm --prefix apps/frontend run typecheck
npm --prefix apps/frontend run test:e2e
```

The browser suite uses Playwright Chromium and launches isolated demo services. See [Browser acceptance](../../docs/TESTING.md#browser-acceptance) for browser installation and test setup.

## Framework references

The frontend was bootstrapped with [create-next-app](https://nextjs.org/docs/app/api-reference/cli/create-next-app). The original starter resources are available as framework references:

- [Next.js documentation](https://nextjs.org/docs) and [Learn Next.js](https://nextjs.org/learn)
- [Next.js source repository](https://github.com/vercel/next.js)
- [Font optimization](https://nextjs.org/docs/app/building-your-application/optimizing/fonts) and [Geist](https://vercel.com/font)
- [Next.js deployment documentation](https://nextjs.org/docs/app/building-your-application/deploying) and [Vercel](https://vercel.com/new)

## Related documents

- [Project README](../../README.md)
- [Architecture](../../docs/ARCHITECTURE.md)
- [Writing a novel](../../docs/USER_GUIDE.md)
