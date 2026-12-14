# HTML Blog Structure Guide

Every blog is a single self-contained HTML file. No external CSS files. No JS dependencies.
All styles in `<style>` inside `<head>`. All scripts at bottom of `<body>`.

---

## Required HTML Skeleton

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <!-- 1. SEO META BLOCK (see seo-schema.md) -->
  <!-- 2. Google Fonts link -->
  <!-- 3. <style> with ALL CSS -->
</head>
<body>
  <div id="progress-bar"></div>   <!-- reading progress -->
  <header>...</header>             <!-- sticky nav -->
  <section class="hero">...</section>
  <div class="intro-strip">...</div>
  <nav class="toc">...</nav>       <!-- table of contents -->
  <main class="body">
    <!-- section blocks -->
    <div class="products-section">...</div>
    <div class="tags">...</div>
  </main>
  <footer>...</footer>
  <script><!-- progress bar + IntersectionObserver --></script>
</body>
</html>
```

---

## Component Specs

### Reading Progress Bar
```html
<div id="progress-bar"></div>
```
```css
#progress-bar {
  position: fixed; top: 0; left: 0;
  height: 3px; width: 0%;
  background: linear-gradient(90deg, var(--primary), var(--accent));
  z-index: 9999; transition: width 0.1s linear;
}
```
```js
window.addEventListener('scroll', () => {
  const pct = (document.documentElement.scrollTop /
    (document.documentElement.scrollHeight - window.innerHeight)) * 100;
  document.getElementById('progress-bar').style.width = pct + '%';
});
```

---

### Sticky Header
```css
header {
  position: sticky; top: 0; z-index: 100;
  background: rgba(VAR_DARK, 0.96);
  backdrop-filter: blur(12px);
  display: flex; align-items: center;
  justify-content: space-between;
  padding: 16px 40px;
  border-bottom: 1px solid rgba(VAR_ACCENT, 0.2);
}
```

---

### Hero Section (MANDATORY structure)
```html
<section class="hero">
  <div class="hero-bg"></div>       <!-- Unsplash background via CSS -->
  <div class="hero-overlay"></div>  <!-- gradient darken -->
  <div class="hero-content">
    <div class="hero-pill">Niche · Year Edition</div>
    <h1>Headline with <em>Keyword</em> Here</h1>
    <div class="hero-meta">
      <span>By BrandName</span>
      <div class="dot"></div>
      <span>X min read</span>
    </div>
  </div>
  <div class="hero-scroll">Scroll</div>
</section>
```
```css
.hero-bg {
  background-image: url('UNSPLASH_URL');
  background-size: cover;
  background-position: center;
  transform: scale(1.05);
  animation: heroZoom 12s ease-out forwards;
  filter: brightness(0.4);
}
@keyframes heroZoom { to { transform: scale(1); } }
.hero-overlay {
  background: linear-gradient(to top,
    rgba(10,8,5,0.95) 0%,
    rgba(10,8,5,0.4) 50%,
    transparent 100%);
}
```

---

### Section Block (scroll-animated)
```html
<div class="section-block" id="s1">
  <div class="section-header">
    <div class="section-num">01</div>
    <h2 class="section-title">Section <span>Title</span></h2>
  </div>
  <!-- image (full, split, or duo) -->
  <!-- content paragraphs -->
  <!-- optional tip-box or callout -->
</div>
```
```css
.section-block { opacity: 0; transform: translateY(30px); transition: opacity 0.7s, transform 0.7s; }
.section-block.visible { opacity: 1; transform: translateY(0); }
```
```js
const obs = new IntersectionObserver(entries =>
  entries.forEach(e => e.isIntersecting && e.target.classList.add('visible')),
  { threshold: 0.1, rootMargin: '0px 0px -60px 0px' }
);
document.querySelectorAll('.section-block').forEach(el => obs.observe(el));
```

---

### Image Layouts — Pick per section for variety

**Full bleed** (use for hero-like sections, widest impact):
```html
<img src="UNSPLASH_URL" alt="Descriptive alt text" class="img-full">
<p class="img-caption">Italic caption describing the image.</p>
```
```css
.img-full { width:100%; aspect-ratio:16/9; object-fit:cover; border-radius:16px;
  box-shadow:0 8px 40px rgba(0,0,0,0.12); transition:transform 0.5s; }
.img-full:hover { transform:scale(1.015); }
.img-caption { font-size:0.75rem; color:var(--light-text); text-align:center;
  margin-top:-18px; margin-bottom:28px; font-style:italic; }
```

**Split layout** (image + text side by side):
```html
<div class="split">
  <img src="URL" alt="..." class="split-img">
  <div class="split-text"><p>Content...</p></div>
</div>
```
```css
.split { display:grid; grid-template-columns:1fr 1fr; gap:32px; align-items:center; }
.split-img { width:100%; aspect-ratio:4/5; object-fit:cover; border-radius:12px; }
```

**Reverse split** (text left, image right):
```html
<div class="split reverse">...</div>
```
```css
.split.reverse { direction:rtl; }
.split.reverse > * { direction:ltr; }
```

**Duo grid** (two images side by side):
```html
<div class="img-duo">
  <img src="URL1" alt="...">
  <img src="URL2" alt="...">
</div>
```
```css
.img-duo { display:grid; grid-template-columns:1fr 1fr; gap:14px; }
.img-duo img { width:100%; aspect-ratio:5/4; object-fit:cover; border-radius:10px; }
```

---

### Tip Box (sage green)
```html
<div class="tip-box">
  <div class="tip-icon">💡</div>
  <div>
    <strong>Pro Tip</strong>
    <p>Tip content here.</p>
  </div>
</div>
```
```css
.tip-box { background:linear-gradient(135deg,#eef6ee,#f0f8f0);
  border:1px solid var(--secondary-light); border-left:4px solid var(--secondary);
  border-radius:12px; padding:22px 28px; margin:36px 0;
  display:flex; gap:16px; align-items:flex-start; }
.tip-box strong { color:var(--secondary); display:block;
  font-size:0.78rem; letter-spacing:2px; text-transform:uppercase; margin-bottom:6px; }
```

---

### Callout / Stat Block (dark)
```html
<div class="callout">
  <div class="callout-num">₹399</div>
  <div class="callout-text">Compelling statement or stat that makes reader stop.</div>
</div>
```
```css
.callout { background:var(--dark); border-radius:16px; padding:40px 48px;
  margin:48px 0; display:flex; align-items:center; gap:32px; }
.callout-num { font-family:var(--font-display); font-size:4.5rem;
  font-weight:700; color:var(--accent); line-height:1; flex-shrink:0; }
.callout-text { font-family:var(--font-display); font-size:1.4rem;
  color:rgba(255,255,255,0.8); font-style:italic; line-height:1.5; }
```

---

### Divider (ornamental)
```html
<div class="divider"><div class="divider-inner">✦</div></div>
```
```css
.divider { text-align:center; margin:72px 0; position:relative; }
.divider::before { content:''; position:absolute; top:50%; left:0; right:0;
  height:1px; background:var(--border); }
.divider-inner { position:relative; display:inline-block;
  background:var(--bg); padding:0 24px;
  font-family:var(--font-display); font-size:1.6rem; color:var(--accent); }
```

---

### Product Cards Section
```html
<section class="products-section">
  <div class="ps-label">Shop the Look</div>
  <h2>🛒 Find These on Amazon</h2>
  <p class="ps-sub">Curated picks across every budget.</p>
  <div class="products-grid">
    <!-- CARD -->
    <div class="product-card">
      <div class="pc-icon">💡</div>
      <h4>Product Name</h4>
      <span class="badge">₹299 – ₹799</span>
      <p class="pc-desc">Short 2-line description of why it's great.</p>
      <!-- REPLACE WITH AFFILIATE LINK -->
      <a class="buy-btn" href="AFFILIATE_URL_HERE" target="_blank" rel="nofollow sponsored">
        Buy on Amazon →
      </a>
      <p class="affiliate-note"><!-- REPLACE WITH AFFILIATE LINK --></p>
    </div>
  </div>
</section>
```
```css
.products-section { background:var(--dark); border-radius:20px; padding:48px; margin:72px 0 40px; }
.products-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:20px; }
.product-card { background:var(--card-bg); border:1px solid rgba(255,255,255,0.08);
  border-radius:14px; padding:24px 20px; position:relative; overflow:hidden;
  transition:transform 0.3s, background 0.3s; }
.product-card::before { content:''; position:absolute; top:0; left:0; right:0;
  height:2px; background:linear-gradient(90deg,var(--primary),var(--accent));
  opacity:0; transition:opacity 0.3s; }
.product-card:hover { transform:translateY(-4px); }
.product-card:hover::before { opacity:1; }
.buy-btn { display:block; background:linear-gradient(135deg,#ff9900,#e68a00);
  color:white; text-align:center; padding:10px; border-radius:8px;
  font-size:0.8rem; font-weight:700; text-decoration:none;
  transition:opacity 0.2s,transform 0.2s; }
.buy-btn:hover { opacity:0.9; transform:scale(1.02); }
.affiliate-note { font-size:0.68rem; color:rgba(255,255,255,0.2); text-align:center; margin-top:6px; }
```

**Affiliate link rules:**
- If user provides link → use it directly as `href`
- If no link provided → use: `https://www.amazon.in/s?k=SEARCH+TERM` as placeholder
- Always add `rel="nofollow sponsored"` to affiliate links
- Always add HTML comment `<!-- REPLACE WITH AFFILIATE LINK -->` on the line
- Adding/removing cards MUST NOT break the grid (auto-fit handles it)

---

### Mobile Responsive Rules
```css
@media(max-width:680px) {
  header { padding:14px 20px; }
  .nav-links { display:none; }
  .hero-content { padding:48px 24px; }
  h1 { font-size:2.2rem; }
  .split { grid-template-columns:1fr; }
  .split.reverse { direction:ltr; }
  .img-grid-3 { grid-template-columns:1fr 1fr; }
  .toc-grid { grid-template-columns:1fr; }
  .callout { flex-direction:column; text-align:center; padding:32px 24px; }
  .products-section { padding:28px 20px; }
  .body { padding:0 20px 60px; }
}
```

---

## Variable Naming Rules
Always use CSS variables — never hardcode colors. Every palette provides:
`--bg, --warm, --primary, --primary-light, --accent, --accent-light,`
`--secondary, --secondary-light, --dark, --darkest, --mid-text, --light-text, --border, --card-bg`

Typography variables: `--font-display, --font-body, --font-logo`
