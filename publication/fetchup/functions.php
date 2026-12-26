<?php
defined('ABSPATH') || exit;
// Astra remains the parent. Keep plugin hooks for consent, analytics, ads and SEO.
add_filter('template_include', static function($path) {
    return (is_front_page() || is_home() || is_archive() || is_search() || is_404() || is_singular(['post','page']))
        ? __DIR__.'/edition.php' : $path;
}, 99);
function od_asset($name){return get_stylesheet_directory_uri().'/assets/'.$name;}
function od_visual($name){return esc_url(od_asset($name));}
function od_social(){
    $profiles=json_decode(file_get_contents(__DIR__.'/social.json'),true);
    return array_filter((array)$profiles,static fn($url)=>is_string($url)&&wp_http_validate_url($url)&&str_starts_with($url,'https://'));
}
function od_profiles(){
    if(!od_social())return;
    echo '<div class="od-profiles">';
    foreach(od_social() as $name=>$url)echo '<a rel="me" href="'.esc_url($url).'">'.esc_html($name).'</a>';
    echo '</div>';
}
function od_archive(){ $c=get_category_by_slug('technology');return $c ? get_category_link($c) : home_url('/blog/'); }
function od_catalog(){
    return [
        2684=>['Cloud','Find missing Kubernetes logs after a crash','Compare the current container with its previous run to recover the clue that vanished after a restart.','pods'],
        2683=>['AI agents','How an AI agent can refund $50 twice','Follow one payment through a retry and see where an idempotency key belongs.','refund'],
        2680=>['Debugging','How Context Mode narrows a 1,000-line log','A failed checkout returns a single match. The line above it gives you a better question.','trace'],
        2678=>['Development','How Astro loads less JavaScript','Explore how islands of interactivity work inside a mostly static page.','web'],
        2667=>['Local AI','Building a Telegram bot with a local AI model','Trace a Telegram request through a bot that runs inference with Ollama.','bot'],
        2661=>['Development','What Meta Code Proof can tell us about software bugs','An introduction to AI-assisted code verification.','proof'],
        2644=>['Security','A closer look at Vigilo','How the open-source scanner fits into infrastructure monitoring.','shield'],
        2641=>['Software',null,null,'web'],
        2639=>['AI agents','Building an AI swarm with AgentJam','How multiple agents can work on a shared task.','bot']
    ];
}
function od_info($p){
    $item=od_catalog()[$p->ID]??['Technology',null,null,null];
    $item[1]??=get_the_title($p);
    $item[2]??=wp_trim_words(wp_strip_all_tags(get_the_excerpt($p)),26);
    return $item;
}
function od_label(){
    $names=['about'=>'About','contact'=>'Contact','privacy-policy-2'=>'Privacy policy','disclaimer'=>'Disclaimer','terms-and-conditions'=>'Terms and conditions'];
    if(is_404())return 'Page not found';
    if(is_search())return 'Search results for “'.get_search_query(false).'”';
    if(is_category('technology')||is_home())return 'Technology';
    if(is_archive())return wp_strip_all_tags(get_the_archive_title());
    return $names[get_post_field('post_name',get_queried_object_id())]??get_the_title(get_queried_object_id());
}
function od_seo_titles(){
    return [
        2639=>'Build an AI Swarm with AgentJam',
        2644=>'Vigilo: Complete Setup Guide, Features & Use Cases',
        2661=>'Meta Code Proof: Setup & Use Cases',
        2667=>'Build a Private Local AI Telegram Bot',
        2678=>'Astro: Complete Setup Guide, Features & Use Cases',
        2680=>'Debug Long Logs with Context Mode',
        2683=>'Prevent Duplicate AI Refunds with Idempotency',
        2684=>'Find Missing Kubernetes Logs After a Crash',
        2704=>'Why git stash leaves new files behind',
    ];
}
function od_alt_map(){
    return [
        2639=>'Illustration of connected AI agents collaborating in a swarm',
        2644=>'Illustration representing Vigilo infrastructure security scanning',
        2661=>'Illustration representing formal code verification checks',
        2667=>'Illustration of a private local AI Telegram bot running on Ollama',
        2678=>'Illustration representing Astro static-first islands architecture',
        2680=>'Illustration of narrowing checkout logs to root-cause lines',
        2683=>'Illustration of idempotency keys preventing duplicate AI refunds',
        2684=>'Illustration of Kubernetes container pods and crash log recovery',
        2704=>'Illustration representing Git stash snapshots of tracked and untracked files',
    ];
}
function od_title(){
    if(is_front_page())return 'FetchUp | Technology News, AI & Innovation';
    if(is_single()){
        $id=get_queried_object_id();
        $seo=od_seo_titles()[$id]??od_label();
        return $seo.' | FetchUp';
    }
    return od_label().' | FetchUp';
}
function od_description(){
    $post_descriptions=[
        2639=>'Learn how AgentJam connects specialized AI agents via MCP and SDKs to delegate tasks, collaborate across sandboxes, and move past single-agent loops.',
        2644=>'Set up CERT-EU\'s open-source Vigilo scanner to audit attack surfaces, spot shadow IT, check CI/CD releases, and support security compliance workflows.',
        2661=>'Understand how Meta Code Proof applies AI-assisted formal verification to catch logic bugs, integrate with code checks, and complement human audits.',
        2667=>'Build a private Telegram AI bot powered locally by Ollama with zero API fees. Covers architecture, context sizing, setup steps, and hardware needs.',
        2678=>'Learn how Astro\'s islands architecture ships less JavaScript for faster Core Web Vitals, with setup steps, framework comparisons, and real use cases.',
        2680=>'See how Context Mode narrows a 1,000-line checkout failure log to the key signal—plus a local example, follow-up prompt, and secret-redaction tips.',
        2683=>'See how a payment timeout causes an AI support agent to refund $50 twice, and stop retries safely with idempotency keys and StripeClient testing.',
        2684=>'Recover vanished Kubernetes container logs after a pod crash using kubectl logs --previous, and compare persistent logging options for production.',
        2704=>'Learn why git stash skips new untracked files, how git stash push -u saves them safely, and how to inspect and restore with apply before dropping.',
    ];
    if(is_single()){
        $id=get_queried_object_id();
        return $post_descriptions[$id]??wp_strip_all_tags(od_info(get_queried_object())[2]);
    }
    if(is_category('technology')||is_home())return 'Browse all FetchUp technology guides covering AI agents, idempotency, local Ollama bots, Kubernetes logs, security scanners, Astro, and Git workflows.';
    $descriptions=[
        'contact'=>'Contact FetchUp at admin@fetchup.xyz for technical corrections, reader feedback, software and AI news tips, or business and advertising inquiries.',
        'about'=>'Learn how FetchUp covers software engineering, AI agents, and cloud infrastructure, plus our editorial standards, independence policy, and corrections.',
        'watch-ai-agent-refund-idempotency'=>'Watch a 6-minute sandbox demo of how payment timeouts trigger double AI refunds and how idempotency keys stop retries from charging twice.',
        'privacy-policy-2'=>'How FetchUp uses cookies, advertising services, analytics and information you share.',
        'terms-and-conditions'=>'Terms for reading, sharing and using material from FetchUp.',
        'disclaimer'=>'Important limits on technology guidance, product coverage and commercial links at FetchUp.',
    ];
    return (is_page()?$descriptions[get_post_field('post_name',get_queried_object_id())]??null:null)??'Independent guides to AI agents, cloud infrastructure, Kubernetes, local LLMs, debugging, and modern web development—written clearly for engineers.';
}
function od_share(){
    $id=get_queried_object_id();
    $art=is_single()?(od_catalog()[$id][3]??null):null;
    if(is_single()&&!$art&&has_post_thumbnail($id))return get_the_post_thumbnail_url($id,'large');
    return od_asset(($art?:'share').'.jpg');
}
add_filter('surerank_final_title','od_title',99);
add_filter('pre_get_document_title','od_title',999);
add_filter('surerank_set_meta',static function($m){
    foreach(['page','facebook','twitter'] as $key){
        $m[$key.'_title']=od_title();
        $m[$key.'_description']=od_description();
        if($key!=='page')$m[$key.'_image_url']=od_share();
    }
    $m['facebook_image_width']=1200;$m['facebook_image_height']=630;
    return $m;
},99);
add_filter('get_site_icon_url',static fn($url,$size)=>od_asset($size>64?'logo.png':'favicon.png'),20,2);
add_action('wp_head',static function(){
    echo '<link rel="icon" type="image/svg+xml" href="'.esc_url(od_asset('icon.svg')).'">';
    if(!defined('SURERANK_VERSION')){
        echo '<meta name="description" content="'.esc_attr(od_description()).'">';
        foreach(['title'=>od_title(),'description'=>od_description(),'image'=>od_share()] as $key=>$value)
            echo '<meta property="og:'.$key.'" content="'.esc_attr($value).'"><meta name="twitter:'.$key.'" content="'.esc_attr($value).'">';
        echo '<meta name="twitter:card" content="summary_large_image">';
    }
});
// Supply the publication graph for editorial templates. Preserve SureRank for
// titles, canonicals, social cards, robots, sitemaps and other post types.
add_action('wp',static function(){
    if(!(is_front_page()||is_home()||is_archive()||is_search()||is_404()||is_singular(['post','page'])))return;
    if(class_exists('SureRank\Inc\Schema\Schemas')){
        remove_action('surerank_print_meta',[SureRank\Inc\Schema\Schemas::get_instance(),'print_schema_data'],10);
    }
    if(!is_search()&&!is_404())add_action('wp_head','od_graph',95);
},20);
function od_graph(){
    $root=home_url('/');$org=['@id'=>$root.'#publisher'];$site=['@id'=>$root.'#website'];
    $url=is_singular()?get_permalink(get_queried_object_id()):get_pagenum_link(max(1,get_query_var('paged')),false);
    $graph=[
        $org+['@type'=>'Organization','name'=>'FetchUp','url'=>$root,'logo'=>['@type'=>'ImageObject','url'=>od_asset('logo.png')]],
        $site+['@type'=>'WebSite','name'=>'FetchUp','url'=>$root,'publisher'=>$org],
        ['@id'=>$url.'#webpage','@type'=>is_archive()?'CollectionPage':'WebPage','name'=>od_title(),'url'=>$url,'description'=>od_description(),'isPartOf'=>$site]
    ];
    if(is_single()){
        $p=get_queried_object();$by=get_the_author_meta('display_name',$p->post_author);
        $author=in_array($by,['FetchUp',''],true)?$org:['@type'=>'Person','name'=>$by];
        $graph[]=['@type'=>'Article','headline'=>wp_strip_all_tags(get_the_title($p)),'datePublished'=>get_the_date('c',$p),'dateModified'=>get_the_modified_date('c',$p),'publisher'=>$org,'author'=>$author,'image'=>od_share(),'mainEntityOfPage'=>['@id'=>$url.'#webpage']];
        $graph[]=['@type'=>'BreadcrumbList','itemListElement'=>[
            ['@type'=>'ListItem','position'=>1,'name'=>'Home','item'=>$root],
            ['@type'=>'ListItem','position'=>2,'name'=>'Technology','item'=>od_archive()],
            ['@type'=>'ListItem','position'=>3,'name'=>od_label(),'item'=>$url]]];
    }
    if(is_page(2706)){
        // Date-only value matches current live page; YouTube returned a bot-check/HTTP 429
        // from automation, so confirm exact snippet.publishedAt in YouTube Studio before adding time.
        $graph[]=[
            '@type'=>'VideoObject',
            '@id'=>$url.'#video',
            'name'=>'How an AI Agent Can Refund $50 Twice (and How to Stop It)',
            'description'=>'A six-minute animated sandbox scenario explaining duplicate AI refunds, lost acknowledgements, idempotency keys, and how to distinguish a retry from a separately approved return.',
            'thumbnailUrl'=>['https://i.ytimg.com/vi/LPiW8tW2vN8/maxresdefault.jpg'],
            'uploadDate'=>'2026-12-19',
            'duration'=>'PT5M48S',
            'embedUrl'=>'https://www.youtube.com/embed/LPiW8tW2vN8',
            'sameAs'=>'https://www.youtube.com/watch?v=LPiW8tW2vN8',
            'url'=>$url,
            'publisher'=>$org,
            'mainEntityOfPage'=>['@id'=>$url.'#webpage'],
            'hasPart'=>[
                ['@type'=>'Clip','name'=>'One return, two refunds?','startOffset'=>0,'endOffset'=>50,'url'=>'https://www.youtube.com/watch?v=LPiW8tW2vN8&t=0s'],
                ['@type'=>'Clip','name'=>'Two paths to the same timeout','startOffset'=>50,'endOffset'=>102,'url'=>'https://www.youtube.com/watch?v=LPiW8tW2vN8&t=50s'],
                ['@type'=>'Clip','name'=>'Why a second request can succeed','startOffset'=>102,'endOffset'=>161,'url'=>'https://www.youtube.com/watch?v=LPiW8tW2vN8&t=102s'],
                ['@type'=>'Clip','name'=>'How idempotency works','startOffset'=>161,'endOffset'=>227,'url'=>'https://www.youtube.com/watch?v=LPiW8tW2vN8&t=161s'],
                ['@type'=>'Clip','name'=>'When the same amount is a new return','startOffset'=>227,'endOffset'=>284,'url'=>'https://www.youtube.com/watch?v=LPiW8tW2vN8&t=227s'],
                ['@type'=>'Clip','name'=>'The lost reply test','startOffset'=>284,'endOffset'=>348,'url'=>'https://www.youtube.com/watch?v=LPiW8tW2vN8&t=284s'],
            ],
        ];
    }
    if(od_social())$graph[0]['sameAs']=array_values(od_social());
    echo '<script type="application/ld+json">'.wp_json_encode(['@context'=>'https://schema.org','@graph'=>$graph],JSON_HEX_TAG|JSON_UNESCAPED_SLASHES).'</script>';
}
add_action('pre_get_posts',static function($q){
    if(is_admin()||!$q->is_main_query())return;
    if($q->is_search()||$q->is_home()||$q->is_tag()||$q->is_author()||$q->is_date()){
        $q->set('post_type','post');$q->set('category_name','technology');
    }
});
add_action('wp_enqueue_scripts',static function(){
    wp_enqueue_style('od',get_stylesheet_uri(),[],filemtime(__DIR__.'/style.css'));
    wp_enqueue_script('od',get_stylesheet_directory_uri().'/theme.js',[],filemtime(__DIR__.'/theme.js'),true);
},100);
function od_article_styles($html){
    // Legacy channel promotions have their own anchors. Keep individual video links.
    if(isset(od_catalog()[get_the_ID()])){
        $html=strtr($html,[
            'Watch the 40-Second Short Breakdown on YouTube'=>'Watch the walkthrough on YouTube',
            'https://www.youtube.com/shorts/LPiW8tW2vN8'=>'https://www.youtube.com/watch?v=LPiW8tW2vN8',
            'FetchUp Editorial Team'=>'Publication commentary (original edition)',
        ]);
    }
    if(!str_contains($html,'fetchup-article-container')){
        $parser=new WP_HTML_Tag_Processor($html);
        while($parser->next_tag()){
            if(in_array($parser->get_tag(),['PRE','TABLE'],true))$parser->set_attribute('tabindex','0');
        }
        return $parser->get_updated_html();
    }
    $html=preg_replace('~<style\b[^>]*>.*?</style>~is','',$html);
    if(isset(od_catalog()[get_the_ID()])){
        // Replace misleading stock imagery and retire stale embedded scripts in
        // these imported templates only. The database copy remains untouched.
        $html=preg_replace('~<img\\b[^>]*images\\.unsplash\\.com/[^>]*>~i','',$html);
        $html=preg_replace('~<script\\b[^>]*>.*?</script>~is','',$html);
        $html=preg_replace('~<h1\\b[^>]*>.*?</h1>~is','',$html,1);
    }
    if(get_the_ID()===2678){
        $html=preg_replace('~<section class="hero">\s*(?:</?div[^>]*>\s*)+</section>~i','',$html);
    }
    $parser=new WP_HTML_Tag_Processor($html);
    while($parser->next_tag()){
        if(in_array($parser->get_tag(),['PRE','TABLE'],true))$parser->set_attribute('tabindex','0');
        if(in_array($parser->get_tag(),['DIV','P','SPAN','A','SECTION','ASIDE','HEADER','H1','H2','H3','H4','PRE','CODE','TABLE','TH','TD','NAV','UL','LI','STRONG'],true))$parser->remove_attribute('style');
    }
    return $parser->get_updated_html();
}

// Retire empty legacy archives without deleting terms or disturbing the default.
add_action('wp',static function(){
    if(!is_category())return;
    $term=get_queried_object();
    if($term && !$term->count && in_array($term->slug,['education','fashion-grooming','health-lifestyle','home-decor-lifestyle','how-to-guides','skincare-wellness','tech-productivity','uncategorized'],true)){
        global $wp_query;
        $wp_query->set_404();status_header(404);nocache_headers();
    }
},1);

function od_hide_former_profile($html){
    $html=preg_replace('~<a\b[^>]*href=["\x27]https?://(?:www\.)?youtube\.com/@openstackdaily/?["\x27][^>]*>.*?</a>~is','',$html);
    // Clean dangling leading separator left after removing the former handle anchor (e.g. post 2639).
    $html=preg_replace('~<div>\s*(?:&nbsp;|\s)*\|\s*(?:&nbsp;|\s)*(<a\b)~i','<div>$1',$html);
    // Avoid emitting duplicate inline VideoObject on page 2706 once unified in od_graph().
    if(is_page(2706))$html=preg_replace('~<script\b[^>]*type=["\x27]application/ld\+json["\x27][^>]*>.*?</script>~is','',$html);
    // Drop legacy callout boxes that became empty after removing the former handle link.
    $html=preg_replace('~<div\b[^>]*class=["\x27][^"\x27]*fetchup-youtube-callout[^"\x27]*["\x27][^>]*>(?:(?!<a\b).)*?</div>\s*</div>~is','',$html);
    return $html;
}
add_filter('the_content','od_hide_former_profile',98);
add_filter('the_excerpt_rss','od_hide_former_profile',98);
