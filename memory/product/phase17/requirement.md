# Phase 17: Brand kit download
Version: phase-17

Goal: the owner can download every Fieldwork brand asset in one place, as individual files or one ZIP, built from the exact brand already used on the site (Fieldwork wordmark in Gambarino 400 with "OPS DESK" vermilion mark, warm paper, ink, vermilion).

## Functional requirements
- REQ-700 [always] Admin shall have a "Brand kit" page listing every asset with a preview and a Download button, plus "Download everything (ZIP)".
- REQ-701 [always] Logos shall include: primary wordmark (Fieldwork + OPS DESK), wordmark only, a square monogram/icon mark, each as SVG with text converted to outlines, plus PNG at 1x/2x/4x, in three colourways: ink on transparent, paper/white on transparent (for dark backgrounds), vermilion accent version (interpreted).
- REQ-702 [always] Icons shall include favicon set (ICO, 16/32/180/192/512 PNG) and a square social avatar 1080x1080 on paper and on ink backgrounds.
- REQ-703 [always] Social banners shall include LinkedIn company cover (1128x191), LinkedIn personal (1584x396), X header (1500x500), Facebook cover (1640x624 safe area), YouTube banner (2560x1440, safe area), and the existing OG share images (1200x630) (interpreted).
- REQ-704 [always] A colour sheet shall list each brand colour with name, HEX, RGB and CMYK, also as a downloadable ASE or JSON and CSS variables file (interpreted).
- REQ-705 [always] Typography shall name Gambarino (headlines, always weight 400, never bold or italic) and the body/mono fonts in use, with links to their official free download pages and licence notes; font files themselves are not redistributed (interpreted).
- REQ-706 [always] A one-page-per-topic Brand guidelines PDF shall cover logo usage (clear space, minimum size, do and don't), colours, type, voice (plain, human, no em/en dashes), and image style.
- REQ-707 [always] An HTML email signature for hello@fieldworkopsdesk.com shall be included with copy-to-clipboard and Gmail paste steps (interpreted).
- REQ-708 [always] Assets shall be generated from the site's real fonts and colours and look identical to the live header logo; no AI-generated logos.
- REQ-709 [always] The Brand kit page shall be admin-only; files are not public (interpreted).
- REQ-710 [always] No em/en dashes in any asset text; no Emergent mention.

# Journeys
- JRN-250: Admin opens Brand kit. expected: every asset group shown with previews and Download buttons.
- JRN-251: Download ZIP. expected: ZIP opens with folders logos/, icons/, social/, colours/, guidelines/, email-signature/ and every listed file inside.
- JRN-252: Open the SVG logo. expected: matches the live header wordmark, text outlined, transparent background.
- JRN-253: Light-on-dark PNG placed on black. expected: readable, crisp at 4x.
- JRN-254: Open each social banner. expected: exact pixel size, key content inside the platform safe area.
- JRN-255: Open guidelines PDF. expected: logo rules, colours with HEX/RGB/CMYK, fonts, voice; no em/en dashes.
- JRN-256: Copy email signature. expected: copies and renders correctly when pasted into Gmail settings.
- JRN-257: Client or anonymous user requests a brand kit file. expected: 401/403.
