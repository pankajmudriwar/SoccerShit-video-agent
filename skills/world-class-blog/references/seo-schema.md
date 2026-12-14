# SEO & Schema Templates

Copy-paste these into every blog. Fill in the CAPS placeholders.

---

## Complete SEO Meta Block (goes inside `<head>`)

```html
<!-- ═══ PRIMARY SEO ═══ -->
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>PRIMARY KEYWORD – SECONDARY ANGLE | BRAND NAME</title>
<!-- Max 60 chars. Include primary keyword near the start. -->

<meta name="description" content="COMPELLING_DESCRIPTION_150_TO_160_CHARS_INCLUDING_KEYWORD">
<!-- Example: "Discover 10 budget home decor ideas that transform any Indian apartment in 2025. Layered lighting, brass accents, and more — with Amazon India links." -->

<meta name="keywords" content="PRIMARY_KEYWORD, LSI_KEYWORD_1, LSI_KEYWORD_2, LSI_KEYWORD_3, BRAND_NAME">
<meta name="author" content="BRAND NAME">
<meta name="robots" content="index, follow">
<link rel="canonical" href="https://YOURDOMAIN.com/SLUG/">

<!-- ═══ OPEN GRAPH (Facebook, WhatsApp, LinkedIn) ═══ -->
<meta property="og:type" content="article">
<meta property="og:title" content="PRIMARY KEYWORD – SECONDARY ANGLE | BRAND NAME">
<meta property="og:description" content="SAME_AS_META_DESCRIPTION">
<meta property="og:image" content="HERO_IMAGE_URL">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:url" content="https://YOURDOMAIN.com/SLUG/">
<meta property="og:site_name" content="BRAND NAME">
<meta property="article:published_time" content="2025-01-01T00:00:00Z">
<meta property="article:author" content="BRAND NAME">
<meta property="article:section" content="NICHE_CATEGORY">
<meta property="article:tag" content="PRIMARY_KEYWORD">

<!-- ═══ TWITTER CARD ═══ -->
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="PRIMARY KEYWORD – SECONDARY ANGLE">
<meta name="twitter:description" content="SAME_AS_META_DESCRIPTION">
<meta name="twitter:image" content="HERO_IMAGE_URL">
<meta name="twitter:site" content="@TWITTER_HANDLE">

<!-- ═══ JSON-LD ARTICLE SCHEMA ═══ -->
<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "Article",
  "headline": "FULL ARTICLE TITLE HERE",
  "description": "SAME AS META DESCRIPTION",
  "image": {
    "@type": "ImageObject",
    "url": "HERO_IMAGE_URL",
    "width": 1200,
    "height": 630
  },
  "author": {
    "@type": "Organization",
    "name": "BRAND NAME",
    "url": "https://YOURDOMAIN.com"
  },
  "publisher": {
    "@type": "Organization",
    "name": "BRAND NAME",
    "logo": {
      "@type": "ImageObject",
      "url": "https://YOURDOMAIN.com/logo.png"
    }
  },
  "datePublished": "2025-01-01T00:00:00Z",
  "dateModified": "2025-01-01T00:00:00Z",
  "mainEntityOfPage": {
    "@type": "WebPage",
    "@id": "https://YOURDOMAIN.com/SLUG/"
  },
  "articleSection": "NICHE_CATEGORY",
  "keywords": ["PRIMARY_KEYWORD", "LSI_KEYWORD_1", "LSI_KEYWORD_2"],
  "inLanguage": "en-IN",
  "wordCount": ESTIMATED_WORD_COUNT
}
</script>

<!-- ═══ BREADCRUMB SCHEMA (optional but great for Google) ═══ -->
<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "BreadcrumbList",
  "itemListElement": [
    { "@type": "ListItem", "position": 1, "name": "Home", "item": "https://YOURDOMAIN.com/" },
    { "@type": "ListItem", "position": 2, "name": "NICHE_CATEGORY", "item": "https://YOURDOMAIN.com/CATEGORY/" },
    { "@type": "ListItem", "position": 3, "name": "ARTICLE TITLE", "item": "https://YOURDOMAIN.com/SLUG/" }
  ]
}
</script>
```

---

## On-Page SEO Checklist

### Title & Headings
- [ ] `<title>` is 50–60 characters, starts with primary keyword
- [ ] `<h1>` appears exactly once — in the hero
- [ ] `<h2>` used for all section titles (7–12 per article)
- [ ] `<h3>` used for sub-points inside sections
- [ ] Primary keyword appears in H1 and at least 2 H2s
- [ ] Headings are descriptive and helpful — not just keyword-stuffed

### Content
- [ ] Primary keyword in first 100 words of body
- [ ] LSI keywords naturally woven throughout (not forced)
- [ ] Every section has ≥200 words of original, helpful content
- [ ] Internal link opportunity noted in footer ("Read more: ...")
- [ ] Affiliate disclaimer in footer (legal requirement)

### Images
- [ ] Every `<img>` has a descriptive `alt` attribute
- [ ] Alt text describes the image + includes keyword where natural
- [ ] Hero image URL used as og:image and in JSON-LD
- [ ] Images are from CDN (Unsplash) — fast load times

### Technical
- [ ] `<html lang="en">` (or "en-IN" for Indian content)
- [ ] `<link rel="canonical">` present
- [ ] No broken internal anchor links (TOC → section IDs)
- [ ] Mobile viewport meta tag present
- [ ] Page loads without external CSS (single file)

---

## Keyword Strategy

### How to identify keywords from the topic

Given topic: "Budget Kitchen Makeover Ideas India 2025"

**Primary keyword:** "budget kitchen makeover ideas India"
**LSI keywords:**
- "kitchen decor on a budget"
- "small kitchen renovation India"
- "affordable kitchen upgrades 2025"
- "kitchen interior design India"

**Weave into:**
- Title: "10 Budget Kitchen Makeover Ideas for Indian Homes in 2025"
- H1: "10 Budget-Friendly Kitchen Makeover Ideas That Work in Indian Homes"
- First paragraph: "...these budget kitchen makeover ideas..."
- Section headings: "Upgrade Your Kitchen Backsplash on a Budget", etc.
- Meta description: "...budget kitchen makeover ideas..."

### Keyword density
- Primary keyword: 0.5–1% (roughly once per 100–150 words)
- LSI keywords: sprinkle naturally — never force
- NEVER repeat the exact phrase more than 5–6 times in the full article

---

## Affiliate Disclosure (mandatory in footer)

```html
<p class="affiliate-disclosure">
  <strong>Affiliate Disclosure:</strong> Some links on this page are affiliate links.
  If you purchase through them, we may earn a small commission at no extra cost to you.
  We only recommend products we genuinely believe in.
</p>
```

Style it subtly — small text, muted color, at the very bottom before copyright.
