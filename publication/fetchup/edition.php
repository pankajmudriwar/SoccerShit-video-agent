<?php
defined('ABSPATH') || exit;
function od_logo(){ ?>
<a class="od-logo" href="<?=esc_url(home_url('/'))?>"><img src="<?=od_visual('icon.svg')?>" alt="" width="36" height="36"><span>Fetch<b>Up</b></span></a>
<?php }
function od_art($p,$lead=false){
    $art=od_info($p)[3];
    if(!$art&&has_post_thumbnail($p)){
        echo get_the_post_thumbnail($p,'large',['loading'=>$lead?'eager':'lazy','fetchpriority'=>$lead?'high':'auto']);return;
    }
    $alt=function_exists('od_alt_map')?(od_alt_map()[$p->ID]??od_info($p)[1]):od_info($p)[1];
    if($art)echo '<img width="800" height="480" alt="'.esc_attr($alt).'" src="'.od_visual($art.'.svg').'" '.($lead?'fetchpriority="high" loading="eager"':'loading="lazy"').'>';
}
function od_story($p,$shape='row'){
    [$tag,$headline,$copy]=od_info($p);$h=$shape==='lead'?'h2':'h3'; ?>
    <article class="od-story <?=esc_attr($shape)?>"><a href="<?=esc_url(get_permalink($p))?>">
    <?php od_art($p,$shape==='lead'); ?>
    <div><span class="od-tag"><?=esc_html($tag)?></span>
    <<?=$h?>><?=esc_html($headline)?></<?=$h?>>
    <?php if($shape!=='pick'):?><p><?=esc_html($copy)?></p><?php endif?>
    <time datetime="<?=esc_attr(get_the_date('c',$p))?>"><?=esc_html(get_the_date('M j, Y',$p))?></time></div></a></article>
<?php }
function od_posts($count,$except=[]){return get_posts(['category_name'=>'technology','numberposts'=>$count,'exclude'=>$except,'post_status'=>'publish','has_password'=>false]);}
function od_nav(){?>
<a href="<?=esc_url(home_url('/'))?>" <?=is_front_page()?'aria-current="page"':''?>>Home</a>
<a href="<?=esc_url(od_archive())?>">Technology</a>
<a href="<?=esc_url(home_url('/about/'))?>">About</a>
<a href="<?=esc_url(home_url('/contact/'))?>">Contact</a>
<?php }
function od_list($items,$heading){
 if(!$items)return; ?>
 <section class="od-section"><div class="od-line"><h2><?=esc_html($heading)?></h2><a href="<?=esc_url(od_archive())?>">All stories</a></div>
 <div class="od-grid"><?php foreach($items as $item)od_story($item,'card');?></div></section>
<?php }
?><!doctype html><html <?php language_attributes();?>><head><meta charset="<?php bloginfo('charset');?>"><meta name="viewport" content="width=device-width,initial-scale=1">
<script>(()=>{let t;try{t=localStorage.getItem('fetchup_theme')}catch{}document.documentElement.dataset.od=t==='dark'||t==='light'?t:matchMedia('(prefers-color-scheme:dark)').matches?'dark':'light'})()</script>
<?php wp_head();?></head>
<body <?php body_class('od');?>><?php wp_body_open();?>
<a class="od-skip" href="#reading">Skip to content</a>
<header class="od-top"><div class="od-wrap od-bar"><?php od_logo();?>
<nav id="od-nav" aria-label="Main"><?php od_nav();od_profiles();?></nav>
<div class="od-tools">
<button id="od-search" aria-controls="finder" aria-expanded="false" aria-label="Search"><svg viewBox="0 0 24 24"><circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/></svg></button>
<button id="od-mode" aria-label="Dark mode" aria-pressed="false"><svg viewBox="0 0 24 24"><path class="moon" d="M21 14A9 9 0 0 1 10 3 9 9 0 1 0 21 14"/><g class="sun"><circle cx="12" cy="12" r="5"/><path d="M12 1v3m0 16v3M1 12h3m16 0h3M4 4l2 2m12 12 2 2M4 20l2-2M18 6l2-2"/></g></svg></button>
<button id="od-menu" aria-label="Menu" aria-controls="od-nav" aria-expanded="false"><svg viewBox="0 0 24 24"><path d="M2 6h20M2 12h20M2 18h20"/></svg></button>
</div></div>
<form id="finder" role="search" hidden action="<?=esc_url(home_url('/'))?>"><div class="od-wrap"><input type="search" name="s" aria-label="Search articles" placeholder="Search technology articles" required><button>Search</button></div></form></header>
<main class="od-wrap" id="reading">
<?php if(is_front_page()):
 $stories=od_posts(12);
 if($stories):
 $lead=array_shift($stories);$picks=[];
 foreach([2683,2680,2678] as $key)foreach($stories as $i=>$story)if($story->ID===$key){$picks[]=$story;unset($stories[$i]);}
 ?>
 <h1 class="od-masthead">FetchUp: Practical Guides to AI, Cloud &amp; Software Engineering</h1>
 <div class="od-feature"><?php od_story($lead,'lead');if($picks):?>
 <section class="od-picks"><h2>Editor’s picks</h2><?php foreach($picks as $p)od_story($p,'pick');?></section><?php endif?></div>
 <p class="od-demo-band">Featured walkthrough: <a href="<?=esc_url(home_url('/watch-ai-agent-refund-idempotency/'))?>">Prevent Duplicate AI Refunds — Watch the 6-Minute Demo</a></p>
 <?php od_list(array_slice($stories,0,6),'Latest technology');
 else:?><h1>Technology</h1><p>There are no published guides available.</p><?php endif;
elseif(is_single()):the_post();$article=get_post();?>
<article class="od-reading"><a class="od-tag" href="<?=esc_url(od_archive())?>">Technology</a>
<h1><?php the_title();?></h1>
<div class="od-credit"><?php $by=get_the_author();echo esc_html($by);?> · <?php the_date('F j, Y');?>
<?php if(get_the_modified_time('U')-get_the_time('U')>86400):?> · Updated <?php the_modified_date('F j, Y');?><?php endif?></div>
<?php od_art($article,true);?>
<div class="od-prose"><?php
// Retire old light-only inline design rules, preserve markup, anchors and article text.
add_filter('the_content','od_article_styles',999);
the_content();remove_filter('the_content','od_article_styles',999);
wp_link_pages();
?></div>
<?php if(comments_open()||get_comments_number())comments_template();?></article>
<?php od_list(od_posts(3,[$article->ID]),'More technology');
elseif(is_page()):the_post();?>
<article class="od-reading"><h1><?=esc_html(od_label())?></h1><div class="od-prose"><?php the_content();if(is_page(['about','contact']))od_profiles();?></div></article>
<?php else:?>
<section class="od-archive"><h1><?=esc_html(od_label())?></h1>
<?php if(have_posts()):while(have_posts()):the_post();od_story(get_post());endwhile;the_posts_pagination();else:?>
<p><?=is_404()?'This page is no longer here.':'No stories matched this search.'?> <a href="<?=esc_url(od_archive())?>">Browse all technology stories</a></p>
<?php endif;?></section>
<?php endif;?>
</main>
<footer class="od-foot"><div class="od-wrap"><div class="od-links"><div><?php od_logo();?>
<p>Independent guides to software, cloud infrastructure and artificial intelligence.</p>
<?php od_profiles();?></div>
<nav aria-label="Publication"><?php od_nav();?></nav>
<nav aria-label="Policies"><a href="<?=esc_url(home_url('/about/#editorial'))?>">Editorial standards</a><a href="<?=esc_url(home_url('/about/#corrections'))?>">Corrections</a><a href="<?=esc_url(home_url('/privacy-policy-2/'))?>">Privacy policy</a><a href="<?=esc_url(home_url('/terms-and-conditions/'))?>">Terms and conditions</a><a href="<?=esc_url(home_url('/disclaimer/'))?>">Disclaimer</a><a href="<?=esc_url(home_url('/disclaimer/#disclosure'))?>">Advertising &amp; affiliates</a></nav></div>
<div class="od-end">© <?=esc_html(wp_date('Y'))?> FetchUp <span>Technology. Intelligence. Innovation.</span></div></div></footer>
<?php wp_footer();?></body></html>
