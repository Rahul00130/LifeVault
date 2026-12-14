# Design system

| Token | Color |
| --- | --- |
| Blush Pink | #FFF0F6 |
| Soft Pink | #FBCFE8 |
| Rose Pink | #EC4899 |
| Deep Rose | #BE185D |
| Royal Plum | #581C87 |
| Dark Plum | #180C24 |

Use theme-relative semantic tokens from frontend/src/styles/global.css. Light mode uses blush surfaces with plum text. Dark mode uses plum surfaces with blush text and high-contrast pink accents. Rose Pink is available for decorative emphasis. Use real text and accessible names for status, never color alone.

The welcome screen uses a shield/lock mark, subtle gradients, translucent panels, a keyboard-operable theme toggle and live connection feedback. Use reusable shadcn-style primitives. As workflows are implemented, add responsive navigation, spacing rules, skeletons, empty/error/success states, keyboard-safe dialogs, toasts and data-backed charts. Respect reduced motion and verify focus and text contrast in both themes.

## Phase 03

Phase 03 extends the shared pink theme with account routes, responsive authentication forms, focus states, password visibility, and mobile account navigation. Motion respects the reduced-motion preference.

## Phase 05

The Vault adds keyboard-operable native upload and confirmation dialogs, pink surface tokens, responsive grid/list cards and genuine multipart progress. Preview results use raster images. Reduced-motion mode disables skeleton and hover animation.

The central dashboard uses the existing pink and plum tokens, responsive cards, a skip-free keyboard command dialog and an accessible calendar. Privacy mode removes detail cards and conceals the account preview. Chart data has an accessible exact-value view and no required animation.

## Dashboard charts and disclosures

Dashboard spending charts share the pink and plum palette, load only when an applicable series exists and provide a text disclosure for the displayed values. Upcoming deadline queries start when their disclosure opens. Privacy mode removes the chart, its tooltip and its text disclosure together.
