# ValetIQ Design System Specification (Phase 1)

## 1. Brand Identity & Assets
- **Product Experiences:**
  - **ValetIQ Command** (`frontend/admin_dashboard/`) — Operations & Intelligence Control Center.
  - **ValetIQ Guest** (`frontend/customer_web/`) — Account-free QR Concierge Experience.
  - **ValetIQ Crew** (`frontend/valet_app/`) — High-Contrast Field Operations App.
- **Brand Mark:** Original geometric trajectory vector mark (`BrandMark` & `BrandLockup` in [BrandMark.tsx](file:///c:/Users/adwai/OneDrive/Documents/LPU/ValetIQ/frontend/admin_dashboard/src/design-system/BrandMark.tsx) and [GuestBrandMark.tsx](file:///c:/Users/adwai/OneDrive/Documents/LPU/ValetIQ/frontend/customer_web/src/design-system/GuestBrandMark.tsx)), with `primary`, `command`, `guest`, `crew`, `monochrome`, and `print` variants, plus favicons in `public/favicon.svg`.

## 2. Design Tokens & Typography
- Centralized in [tokens.css](file:///c:/Users/adwai/OneDrive/Documents/LPU/ValetIQ/frontend/admin_dashboard/src/design-system/tokens.css) (Command Dark *Obsidian Control* & Light *Nordic Enterprise*), [tokens.css](file:///c:/Users/adwai/OneDrive/Documents/LPU/ValetIQ/frontend/customer_web/src/design-system/tokens.css) (Guest *Charcoal* & *Porcelain*), and [valet_theme.dart](file:///c:/Users/adwai/OneDrive/Documents/LPU/ValetIQ/frontend/valet_app/lib/design_system/valet_theme.dart) (Crew *Nighttime* & *Daylight*).
- **Typography:** `Inter` with system-font fallback; `.viq-tabular` (`font-variant-numeric: tabular-nums`) required for ticket codes, KPIs, elapsed timers, bay IDs, and registration plates.
- **Spacing:** `4px` base scale (`4 / 8 / 12 / 16 / 20 / 24 / 32px`).

## 3. Theme Infrastructure
- `ThemeProvider` & `ThemeSwitcher` ([ThemeProvider.tsx](file:///c:/Users/adwai/OneDrive/Documents/LPU/ValetIQ/frontend/admin_dashboard/src/design-system/ThemeProvider.tsx), [ThemeSwitcher.tsx](file:///c:/Users/adwai/OneDrive/Documents/LPU/ValetIQ/frontend/admin_dashboard/src/design-system/ThemeSwitcher.tsx)) support `dark`, `light`, and `system` with `localStorage` validation, safe fallback when storage is unavailable, `matchMedia` listener cleanup, and zero auth data persistence.

## 4. Component Specifications & Safety Guards
- **Primitives ([primitives.tsx](file:///c:/Users/adwai/OneDrive/Documents/LPU/ValetIQ/frontend/admin_dashboard/src/design-system/primitives.tsx)):** `Button`, `IconButton`, `LoadingButton`, `Input`, `Textarea`, `Select`, `Checkbox`, `RadioGroup`, `SearchInput`, `Badge`, `StatusIndicator`, `Surface`/`Card`, `Separator`, `Tooltip`, `Tabs`, `DropdownMenu`, `Skeleton`, `EmptyState`, `ErrorState`, `ConnectivityBanner`, `PageHeader`, `Breadcrumb`, `Pagination`, `ToastRegion`.
- **Overlays ([overlays.tsx](file:///c:/Users/adwai/OneDrive/Documents/LPU/ValetIQ/frontend/admin_dashboard/src/design-system/overlays.tsx)):** Radix-backed `Dialog`, `AlertDialog`, and `Drawer` with focus trapping, focus restoration, `Escape` handling, and scroll lock—replacing `window.prompt` and `window.confirm`.
- **Operational & Data ([operational.tsx](file:///c:/Users/adwai/OneDrive/Documents/LPU/ValetIQ/frontend/admin_dashboard/src/design-system/operational.tsx), [DataTable.tsx](file:///c:/Users/adwai/OneDrive/Documents/LPU/ValetIQ/frontend/admin_dashboard/src/design-system/DataTable.tsx)):** Typed props only (no hardcoded totals or mock health), semantic `<table>` with keyboard-accessible row actions, and React text escaping (no `innerHTML`).
- **Charts ([Charts.tsx](file:///c:/Users/adwai/OneDrive/Documents/LPU/ValetIQ/frontend/admin_dashboard/src/design-system/Charts.tsx)):** `TimeSeriesChart`, `BarComparisonChart`, `UtilizationGauge` with units, keyboard-focusable points, tabular data toggle, separate scales for incompatible units, and forecast uncertainty bands rendered only when `lowerBound` & `upperBound` are provided.
- **Parking Map ([ParkingMap.tsx](file:///c:/Users/adwai/OneDrive/Documents/LPU/ValetIQ/frontend/admin_dashboard/src/design-system/ParkingMap.tsx)):** `SchematicFacilityMap`, `ParkingZone`, `ParkingBay`, `ParkingAisle`, `ParkingLegend`, `BayInspector` with explicit schematic disclaimer, `AVAILABLE` / `OCCUPIED` / `RESERVED` / `BLOCKED` icon+color states, and cross-tenant restriction support.
- **Guest ([GuestComponents.tsx](file:///c:/Users/adwai/OneDrive/Documents/LPU/ValetIQ/frontend/customer_web/src/design-system/GuestComponents.tsx)) & Crew ([crew_components.dart](file:///c:/Users/adwai/OneDrive/Documents/LPU/ValetIQ/frontend/valet_app/lib/design_system/crew_components.dart)):** Preserves written feedback across rating changes, hides internal bay/staff data on Guest pickup cards, notes staff-verified OTP handover, and provides `>= 56dp` touch targets + GPS permission / sync badges for Crew.

## 5. Accessibility & Responsive Rules
- **WCAG 2.2 AA:** Normal text `>= 4.5:1`, large text/UI icons `>= 3.0:1`, visible `:focus-visible` outlines, `aria-live="polite"` status updates, `@media (prefers-reduced-motion: reduce)`.
- **Responsive:** `360px` / `390px` mobile single-column + `48px` touch targets (`58dp` Crew), `768px` tablet 2-column grids, `1024px–1920px` desktop grids without global `overflow-x: hidden`.
