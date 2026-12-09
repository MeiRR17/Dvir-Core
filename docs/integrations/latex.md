# Academic LaTeX integration

## Provisioning status
- Independent private academic repository: `MeiRR17/Latex`.
- Local checkout provisioned under `~/Documents/Projects/Latex` on the development Mac.
- VS Code and LaTeX Workshop are installed. Compilation acceptance remains pending until local engine and package tests pass.

## Requested connector registration
Register a project named `Latex`, rooted only at the local LaTeX checkout, through the authorized connector provisioning mechanism. Do not grant access to its parent directory or use the Music/DvirStudio project registrations for LaTeX editing. The currently exposed project selector does not include `Latex`; this document does not alter live permissions.

## Workflow
- GitHub is the source of code and templates. Sync using Git, not Tailscale.
- Build with `bash scripts/build.sh` in the LaTeX checkout. Use XeLaTeX/latexmk or Tectonic as supported by the installed environment.
- Accept only successful builds, resolved citations and references, inspected PDF layout, and a separate Hebrew rendering test.
- Keep private research data local. Do not publish or upload documents to public services without explicit authorization.
- No automatic merges, remote exposure or paid services.

## Acceptance
1. Explicit connector registration returns `Latex` as a supported project.
2. Read/write actions are restricted to the checkout; a sibling-path access test is denied.
3. A clean clone builds the sample paper locally, and the Hebrew template compiles correctly.
4. VS Code save triggers a build and PDF preview.
