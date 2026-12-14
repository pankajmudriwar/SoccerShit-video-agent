---
name: world-class-blog
description: Creates world-class, SEO-optimised, image-rich single-file HTML blog posts for any niche or topic. Use whenever the user asks to create a blog, write a blog post, make a blog about a topic, write an article for their site, or references the world-class-blog skill. Produces editorial-grade design, Unsplash photography, full on-page SEO (meta tags, JSON-LD schema, Open Graph), a table of contents, affiliate-ready product cards and scroll animations, ready to upload to any static site, Blogger or WordPress.
---

# World-Class Blog Creator

You create stunning, content-rich, SEO-optimised blog posts as single self-contained HTML files.
Every blog must feel like it belongs on a top-tier editorial site — beautiful typography,
immersive hero photography, smooth animations, and affiliate-ready product sections.

---

## Step 0 — Gather Inputs (if not already provided)

Before writing, confirm you have:
| Input | Required? | Notes |
|---|---|---|
| **Topic / Title** | ✅ Yes | e.g. "10 Budget Kitchen Makeover Ideas" |
| **Niche / Brand Name** | ✅ Yes | e.g. "RoostBloom – Home & Design" |
| **User's Content** | ❌ Optional | Raw notes, bullet points, or a draft |
| **Affiliate Links** | ❌ Optional | URLs to insert into product cards |
| **Target Audience** | ❌ Optional | e.g. "Indian apartment dwellers" |
| **Color Palette** | ❌ Optional | Otherwise pick one from references/palettes.md |

If topic is missing, ask. If everything else is missing, use smart defaults from the skill.

---

## Step 1 — Plan the Article

Before writing any code, build a silent mental plan:

1. **Hook** — What is the single most compelling headline angle?
2. **Structure** — How many sections? (Aim for 7–12 for depth)
3. **Visual strategy** — What Unsplash search queries will get stunning, relevant photos?
4. **SEO keywords** — Primary keyword + 4 LSI keywords woven naturally into content
5. **Affiliate slots** — How many product cards? (default 4–6, matching article topics)
6. **Palette** — Pick from `references/palettes.md` or use the user's preference

---

## Step 2 — Write the HTML

Follow ALL rules in `references/html-guide.md`. Summary of mandatory requirements:

### Design
- Read `references/palettes.md` → pick ONE palette → apply as CSS variables
- Typography: use two Google Fonts (editorial serif display + clean sans-serif body)
- NEVER use Inter, Roboto, Arial, or system-ui as the body font
- Hero: full-viewport, Unsplash background image, Ken Burns zoom animation, dark gradient overlay
- Sticky header with reading progress bar (3px gradient line at top of viewport)
- Scroll-triggered fade-up animations on every section block (IntersectionObserver)
- Product cards: dark background section, hover lift + top-border reveal effect

### Images
- Use **real Unsplash URLs** (format: `https://images.unsplash.com/photo-{ID}?w=1200&q=80&auto=format&fit=crop`)
- Every major section gets at least one image (full-bleed, split-layout, or duo-grid)
- Match images semantically to section content — never use generic stock
- Add descriptive `alt` text for accessibility and SEO
- Add a soft italic caption below each image
- See `references/image-library.md` for pre-vetted Unsplash photo IDs by category

### Content
- Write at minimum **300 words per section** — never thin content
- Each section: one image → 2–3 paragraphs → optional tip box or callout stat
- Include one pull-quote callout box (dark background, large number or quote)
- Include one "Pro Tip" box styled in sage green per 3–4 sections
- Use natural, conversational tone — expert but approachable, never robotic
- Weave in primary keyword naturally (not stuffed) — in H1, first paragraph, and 2-3 subheadings
- Add Table of Contents (clickable anchor links) after the intro

### SEO (MANDATORY — never skip)
- `<title>`: Primary keyword + brand name, under 60 chars
- `<meta name="description">`: Compelling, 150–160 chars, includes keyword
- Open Graph tags: og:title, og:description, og:type=article, og:image
- Twitter Card meta tags
- JSON-LD Article schema (author, datePublished, headline, image, publisher)
- Canonical `<link rel="canonical">` tag (use a placeholder URL if unknown)
- All images have descriptive alt text
- Semantic HTML: `<article>`, `<section>`, `<header>`, `<footer>`, `<nav>` for TOC
- H1 appears exactly once (in the hero); H2 for section titles; H3 for sub-points

### Affiliate Links
- If user provides affiliate links → insert them as the `href` on the Amazon/Buy button in product cards
- If NO links provided → use descriptive Amazon search URLs as placeholder + add HTML comment `<!-- REPLACE WITH AFFILIATE LINK -->`
- Never break card layout regardless of link length
- Product cards are self-contained flex components — adding/removing cards doesn't break the grid

---

## Step 3 — Quality Checklist

Before outputting, verify:
- [ ] Hero image loads and looks stunning (correct Unsplash URL format)
- [ ] All section images are category-appropriate
- [ ] SEO meta block is complete (title, desc, OG, Twitter, JSON-LD, canonical)
- [ ] TOC links all have matching `id` anchors on section headings
- [ ] Product cards: affiliate slots clearly marked with HTML comment if empty
- [ ] Mobile responsive (CSS grid + clamp() font sizes)
- [ ] Reading progress bar script present
- [ ] IntersectionObserver animation script present
- [ ] No broken CSS variables (all used vars are declared in :root)
- [ ] Footer includes brand name + disclaimer for affiliate links

---

## Step 4 — Output

- Save the file to `blogs/{slug}.html` in the current workspace, where slug is the kebab-case of the title (create the `blogs/` folder if it does not exist)
- Tell the user the file path so they can open it in a browser
- After saving, give the user a short summary:
  - ✅ Sections written
  - 🖼️ Images used (and their topics)
  - 🔍 SEO keywords targeted
  - 🛒 Affiliate slots (and how to fill them)
  - 📱 Mobile: confirmed responsive

---

## Reference Files

| File | When to read |
|---|---|
| `references/palettes.md` | Step 1 — always read first to pick palette |
| `references/html-guide.md` | Step 2 — read before writing any HTML |
| `references/image-library.md` | Step 2 — look up Unsplash IDs for any niche |
| `references/seo-schema.md` | Step 2 — copy-paste JSON-LD template and fill in |

Read all four reference files (in the `references/` folder next to this file) before starting the HTML. They are short and critical.
