<?php
// WP-CLI only. Run outside the web root from the extracted review kit.
if (!defined('WP_CLI') || !WP_CLI) exit;
$dir=getenv('OD_RELEASE_DIR');
$backup=getenv('OD_BACKUP');
$mode=getenv('OD_MODE');
if (!$dir || !$backup || !in_array($mode,['prepare','activate','restore'],true)) WP_CLI::error('Supply release, backup path and mode.');
if (!is_dir(dirname($backup)) || str_starts_with(realpath(dirname($backup)).'/',realpath(ABSPATH).'/')) WP_CLI::error('Use a private path outside WordPress.');
if (wp_parse_url(home_url(),PHP_URL_HOST)!=='www.fetchup.xyz' && wp_get_environment_type()!=='local') WP_CLI::error('Check canonical host.');
$keys=['blogname','blogdescription','site_icon','stylesheet','template','page_on_front','show_on_front','page_for_posts','default_category'];
$pages=['home','about','contact','disclaimer','terms-and-conditions','privacy-policy-2'];
$state=['url'=>home_url(),'options'=>[],'pages'=>[]];
foreach($keys as $k)$state['options'][$k]=get_option($k);
foreach($pages as $slug){
    $p=get_page_by_path($slug);
    if(!$p || $p->post_status!=='publish' || !is_readable("$dir/pages/$slug.html"))WP_CLI::error("Check $slug before proceeding.");
    $state['pages'][$slug]=['ID'=>$p->ID,'post_title'=>$p->post_title,'post_content'=>$p->post_content];
}
if($mode==='prepare'){
    $out=fopen($backup,'xb');
    if(!$out)WP_CLI::error('Choose a fresh backup filename.');
    chmod($backup,0600);
    $data=wp_json_encode($state,JSON_THROW_ON_ERROR);
    if(fwrite($out,$data)!==strlen($data))WP_CLI::error('Incomplete backup.');
    fclose($out);WP_CLI::success('Scoped page and settings snapshot saved. Also retain the full host backup.');return;
}
if(!is_readable($backup))WP_CLI::error('Missing snapshot.');
$saved=json_decode(file_get_contents($backup),true,512,JSON_THROW_ON_ERROR);
if($saved['url']!==home_url() || array_keys($saved['pages'])!==$pages)WP_CLI::error('Snapshot mismatch.');
$go=$mode==='activate';
if($go){
    if(getenv('FETCHUP_APPROVAL')!=='confirmed' || getenv('OD_HOST_BACKUP')!=='verified')WP_CLI::error('Owner approval and a full restorable backup are required.');
    if($state!==$saved)WP_CLI::error('Site changed since preparation. Review the changes first.');
    if(!get_category_by_slug('technology') || (int)get_option('page_on_front')!==776 || get_option('show_on_front')!=='page')WP_CLI::error('Unexpected front page or taxonomy.');
}
$theme=$go?'fetchup':$saved['options']['stylesheet'];
if(!wp_get_theme($theme)->exists() || wp_get_theme($theme)->errors())WP_CLI::error('Install and validate the theme first.');
foreach($saved['pages'] as $slug=>$page){
    if($page['ID']!==$state['pages'][$slug]['ID'])WP_CLI::error("ID changed for $slug");
    if($go){
        $page['post_content']=file_get_contents("$dir/pages/$slug.html");
        if(!$page['post_content'])WP_CLI::error("Empty content for $slug");
        if($slug==='about')$page['post_title']='About';
    }
    $result=wp_update_post(wp_slash($page),true);
    if(is_wp_error($result))WP_CLI::error($result->get_error_message());
}
foreach(['blogname'=>'FetchUp','blogdescription'=>'Technology. Intelligence. Innovation.'] as $k=>$value)
    update_option($k,$go?$value:$saved['options'][$k]);
if(get_stylesheet()!==$theme)switch_theme($theme);
if(get_stylesheet()!==$theme)WP_CLI::error('Theme switch failed. Restore the snapshot.');
WP_CLI::success('Pages, title, tagline and active theme updated. Purge caches and verify.');
