---
version: 1
slug: "frontend-src-app-jsx"
primary_target: "frontend/src/App.jsx"
related_targets: ["frontend/src/components/AppLayout.jsx","frontend/src/pages/Dashboard.jsx","frontend/src/pages/Intake.jsx","frontend/src/pages/Farmers.jsx","frontend/src/pages/Credits.jsx","frontend/src/pages/Payments.jsx","frontend/src/pages/Statements.jsx","frontend/src/pages/Settings.jsx","frontend/src/pages/FarmerPortal.jsx","frontend/src/pages/Landing.jsx","frontend/src/pages/Login.jsx","frontend/src/pages/Signup.jsx","frontend/src/pages/PasswordReset.jsx","frontend/src/pages/WorkspaceSetup.jsx","frontend/src/App.css","frontend/src/index.css"]
---

## Surface

The MaziwaLog React web application is an Operate surface spanning cooperative-manager, intake-clerk, farmer/member, account, and public entry screens. Manager and clerk use it at the collection-centre desk, including tablets; members check their own records on phones. Preserve the existing React routes, role permissions, API behavior, print views, M-Pesa shop-debt repayment, and Google sign-in.

The task is to make each role's next action and records easy to find, then make milk acceptance, rejection, shop credit, and recorded till receipts easy to reconcile. The member portal must remain limited to the member's own information. The interface must stay light, retain the MaziwaLog name and geometric milk-can mark, and use only accurate product claims. MaziwaLog records cooperative payouts; it does not send or hold them. Existing Uganda imagery must not be presented as Kenyan customer evidence.

## Direction contract

THESIS: Treat a collection day as a dependable field record with its checks beside the work; refuse a generic metric dashboard that hides the ledger.

OWN-WORLD: Use a pale field-green ground, cooperative green for navigation and primary actions, blue for informational states, and muted rust for exceptions. Pair a legible workhorse sans with tabular figures, flat ruled sheets, fixed column alignment, and concise margin notes. Keep standard app navigation and controls.

STORY: Managers reconcile accepted milk, rates, shop balances, statements, and receipts; clerks record sessions and member transactions; members see only their own milk, balances, statements, and shop-debt repayments. Every surface keeps payout recording distinct from money movement.

FIRST VIEWPORT: Keep the familiar role-aware left rail and cooperative utility bar. On Today, place the page title and Record intake action above four compact, labeled totals; give the full-width intake sheet the largest area, keep member rows and numeric columns steady, and place a concise collection-check margin note immediately below it.

FORM: Assigned direction Field Circular, position 5 in the grounded list; seed: f8f6f24b13bda560.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
