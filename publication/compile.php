<?php
// Offline Code Snippets export for an existing Astra installation.
$base=__DIR__.'/fetchup/';
$src=file_get_contents($base.'functions.php');
$css=file_get_contents($base.'style.css');
foreach(['space-grotesk','inter'] as $font)$css=str_replace("assets/$font.woff2","data:font/woff2;base64,".base64_encode(file_get_contents($base."assets/$font.woff2")),$css);
$js=file_get_contents($base.'theme.js');
$source=<<<'SRC'
<?php
defined('ABSPATH') || exit;
if(get_stylesheet()==='fetchup')return;
add_filter('jetpack_disable_seo_tools','__return_true',99);
add_filter('jetpack_seo_meta_tags_enabled','__return_false',99);
add_action('template_redirect',static function(){
    if(is_feed()||is_embed()||is_trackback()||wp_doing_ajax()||is_customize_preview()||is_robots()||is_favicon())return;
    if(is_front_page()||is_home()||is_archive()||is_search()||is_404()||is_singular(['post','page'])){od_render();exit;}
},99);
function od_asset($name){$assets=__ASSETS__;return $assets[$name]??'';}
SRC;
// Only the fixed, reviewed illustration set is eligible for inline embedding.
$art=[];
foreach(['icon','bot','pods','proof','refund','shield','trace','web'] as $key){
    $art[$key.'.svg']='data:image/svg+xml;base64,'.base64_encode(file_get_contents($base.'assets/'.$key.'.svg'));
}
$source.="\nfunction od_visual(\$name){\$art=".var_export($art,true).";return esc_attr(\$art[\$name]??'');}\n";
$source.=substr($src,strpos($src,'function od_social'));
$source=str_replace("file_get_contents(__DIR__.'/social.json')",var_export(trim(file_get_contents($base.'social.json')),true),$source);
$source=str_replace('type="image/svg+xml"','type="image/png"',$source);
$source=substr($source,0,strpos($source,"add_action('wp_enqueue_scripts'"))."add_action('wp_head',static function(){echo ".var_export('<style id="fetchup-edition">'.$css.'</style>',true).";},101);\nadd_action('wp_footer',static function(){echo ".var_export('<script id="fetchup-controls">'.$js.'</script>',true).";},100);\n".substr($source,strpos($source,'function od_article_styles'));
$source.="\nfunction od_render(){global \$wp_query,\$post,\$wp;\n";
foreach(token_get_all(file_get_contents($base.'edition.php')) as $t){
 $source.=is_string($t)?$t:match($t[0]){T_OPEN_TAG=>'',T_CLOSE_TAG=>";\n",T_OPEN_TAG_WITH_ECHO=>'echo ',T_INLINE_HTML=>'echo '.var_export($t[1],true).";\n",default=>$t[1]};
}
echo $source."\n}\n";
