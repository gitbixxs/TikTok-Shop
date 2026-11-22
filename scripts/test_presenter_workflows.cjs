const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
const load = (file, fallback) => {
  const data = JSON.parse(fs.readFileSync(file || path.join(__dirname, '..', 'n8n_workflows', fallback + '.json'), 'utf8'));
  return data.workflow || data;
};
const args = process.argv.slice(2).filter(v => v !== '--schedules-active');
const expectActive = process.argv.includes('--schedules-active');
const factory = load(args[0], 'TTS_05_Presenter_Reel_Factory');
const builder = load(args[1], 'TTS_06_Presenter_Spec_Builder');
const code = (workflow, name) => workflow.nodes.find(n => n.name === name).parameters.jsCode;
const wrap = values => ({ all: () => values.map(json => ({ json })), first: () => ({ json: values[0] }) });
const a = 'https://example.com/product-a.png';
const b = 'https://example.com/product-b.png';
const c = 'https://example.com/product-c.png';
const deId = '1729000000000001';
const shop = 'https://shop.tiktok.com/de/pdp/' + deId;
const review = {status: 'accepted', product_id: 'test_product', de_product_id: deId, source_url: shop, scope: 'production_exact_de_listing', reviewed_by: 'synthetic-test', reviewed_at: '2026-11-22', urls: [a, b, c]};
const validSpec = () => ({
  product_id: 'test_product', de_product_id: deId, gallery_policy: 'production_3_to_5', presenter_image_url: 'https://files.catbox.moe/selpz4.png',
  voice_engine: 'edge', edge_voice: 'de-DE-FlorianMultilingualNeural', voice_ref_url: '',
  product_images_review: review,
  scenes: [
    {id: 'hook', kind: 'images', text: 'Du suchst einen Dampfreiniger?', images: [a, b]},
    {id: 'product', kind: 'images', text: 'Dieses Angebot zeigt einen Dampfreiniger.', images: [b, a]},
    {id: 'usage', kind: 'images', text: 'Details laut Anbieter.', images: [b, c]},
    {id: 'selection', kind: 'images', text: 'Varianten im Shop prüfen.', images: [c, a]},
    {id: 'cta', kind: 'presenter', text: 'Details im Shop.', presenter_image_url: 'pose-cta'}
  ]
});
async function main() {
  for (const workflow of [factory, builder]) {
    for (const node of workflow.nodes.filter(n => n.parameters.jsCode)) new AsyncFunction('$input', '$', '$env', '$execution', node.parameters.jsCode);
    const schedules = workflow.nodes.filter(n => n.type.endsWith('.scheduleTrigger'));
    assert.equal(schedules.length, 1, 'Final exports must not retain a temporary verification timer');
    assert.ok(schedules.every(n => (n.disabled !== true) === expectActive), 'Schedule enablement differs from explicitly expected release state');
    assert.equal(workflow.settings.timezone, 'Europe/Berlin');
    assert.ok(schedules[0].parameters.rule.interval.every(i => i.field === 'days' && i.daysInterval === 1));
    assert.deepEqual(schedules[0].parameters.rule.interval.map(i => [i.triggerAtHour, i.triggerAtMinute]), workflow === factory ? [[8, 30], [14, 0], [20, 0]] : [[8, 0], [13, 30], [19, 30]]);
  }
  const guard = new AsyncFunction('$', '$execution', 'URL', code(factory, 'Build Reel Spec'));
  const runGuard = spec => guard(name => name === 'Load Queue Rows' ? wrap(spec ? [{status: 'queued', reel_key: 'test', spec_json: JSON.stringify(spec)}] : []) : wrap([{base: 2400, current: 2400, overquotaUsed: 0}]), {id: 'test'});
  assert.deepEqual(await runGuard(null), []);
  assert.equal((await runGuard(validSpec()))[0].json.voice_engine, 'edge');
  for (const [change, expected] of [
    [s => delete s.voice_engine, /BLOCKED_STALE_SPEC/],
    [s => s.voice_ref_url = 'https://files.catbox.moe/0mi6t6.wav', /BLOCKED_VOICE/],
    [s => s.edge_voice = 'wrong', /BLOCKED_VOICE/],
    [s => s.voice_engine = 'chatterbox', /BLOCKED_VOICE/],
    [s => delete s.product_images_review, /BLOCKED_ASSET_REVIEW/],
    [s => s.product_images_review = {...review, urls: [a]}, /BLOCKED_ASSET_REVIEW/],
    [s => s.scenes.filter(v => v.images).forEach(v => v.images = [a]), /BLOCKED_IMAGES/],
    [s => s.scenes[0].audio_url = a, /BLOCKED_STALE_MEDIA/],
    [s => s.scenes[4].kind = 'images', /BLOCKED_SPEC/],
    [s => s.scenes[0] = {...s.scenes[4], id: 'hook'}, /BLOCKED_POSE/]
  ]) {
    const spec = validSpec(); change(spec); await assert.rejects(() => runGuard(spec), expected);
  }
  const source = new AsyncFunction('$', '$env', code(builder, 'Build Presenter Spec Row'));
  const galleryGuard = new AsyncFunction('$input', '$', 'URL', code(builder, 'Require Reviewed Product Gallery'));
  const originalRandom = Math.random;
  try {
    for (const term of ['einen Universalreiniger', 'einen tragbaren Dampfreiniger', 'einen LED-Lichtstreifen', 'eine Reinigungsbürste', 'ein Zubehörprodukt']) {
      for (const random of [0.1, 0.9]) {
        Math.random = () => random;
        const product = {product_key: 'test_product', product_name: 'Testprodukt', status: 'approved', tiktok_shop_url: shop, category: 'smart_home_everyday', packshot_image_url: a, key_specs: '', product_images_json: JSON.stringify([a, b, c, review])};
        const selector = name => wrap(name === 'Load Products' ? [product] : []);
        const result = await source.call({helpers: {httpRequest: async () => ({choices: [{message: {content: term}}]})}}, selector, {HF_TOKEN: 'synthetic'});
        const spec = JSON.parse(result[0].json.spec_json);
        assert.equal(spec.voice_engine, 'edge');
        assert.ok(spec.scenes[0].text.includes(term));
        assert.equal(spec.scenes[0].kind, random < 0.5 ? 'images' : 'presenter');
        assert.equal(spec.scenes[4].kind, 'presenter');
        if (random > 0.5) assert.notEqual(spec.scenes[0].presenter_image_url, spec.scenes[4].presenter_image_url);
        assert.equal(new Set(spec.scenes.flatMap(s => s.images || [])).size, 3);
        const checked = await galleryGuard(wrap(result.map(i => i.json)), selector);
        assert.equal(JSON.parse(checked[0].json.spec_json).product_images_review.status, 'accepted');
        await assert.rejects(() => galleryGuard(wrap(result.map(i => i.json)), () => wrap([{...product, product_images_json: JSON.stringify([a, b])}])), /BLOCKED_ASSET_REVIEW/);
      }
    }
  } finally { Math.random = originalRandom; }
  const cropUrls = ['https://example.com/grid.png#tts_crop=0,0,200,200', 'https://example.com/grid.png#tts_crop=220,0,200,200'];
  const fiveReview = {...review, urls: [a, b, c, ...cropUrls], spoken_term_acc: 'einen Polsterreiniger', assets: cropUrls.map((url, i) => ({url, source_url: url.split('#')[0], crop: url.split('#tts_crop=')[1].split(',').map(Number), source_sha256: '1'.repeat(64), pixel_sha256: String(i + 2).repeat(64)}))};
  const fiveProduct = {product_key: 'test_product', product_name: 'Testprodukt', status: 'approved', tiktok_shop_url: shop, category: 'smart_home_everyday', packshot_image_url: a, product_images_json: JSON.stringify([...fiveReview.urls, fiveReview])};
  const unreviewed = {...fiveProduct, product_key: 'unreviewed_first', product_images_json: JSON.stringify([a, b, c])};
  const fiveSelector = name => wrap(name === 'Load Products' ? [unreviewed, fiveProduct] : []);
  const fiveRows = await source.call({helpers: {httpRequest: async () => {throw new Error('Reviewed term must avoid LLM call');}}}, fiveSelector, {});
  const fiveSpec = JSON.parse(fiveRows[0].json.spec_json);
  assert.equal(new Set(fiveSpec.scenes.flatMap(s => s.images || [])).size, 5);
  assert.equal(fiveSpec.product_id, 'test_product');
  assert.equal((await runGuard(fiveSpec))[0].json.gallery_policy, 'production_3_to_5');
  await galleryGuard(wrap(fiveRows.map(i => i.json)), fiveSelector);
  const assets = await new AsyncFunction('$', code(factory, 'Collect Image Assets'))(() => wrap([fiveSpec]));
  assert.equal(assets.length, 5);
  assert.ok(assets.every(v => !v.json.source_url.includes('#')));
  assert.deepEqual(assets.find(v => v.json.key === cropUrls[1]).json.crop, [220, 0, 200, 200]);
  assert.equal(factory.connections['Fetch Asset Binary'].main[0][0].node, 'Crop Reviewed Shop Motif');
  assert.equal(factory.connections['Crop Reviewed Shop Motif'].main[0][0].node, 'Route By Compose');
  assert.equal(factory.connections['Route By Compose'].main[0][0].node, 'Duplicate For Composite');
  assert.equal(factory.connections['Route By Compose'].main[1][0].node, 'Store Asset');
  assert.equal(factory.connections['Composite 9:16'].main[0][0].node, 'Store Asset');
  const composeKey = cropUrls[0] + '&tts_compose=blur916';
  const composeAssets = await new AsyncFunction('$', code(factory, 'Collect Image Assets'))(() => wrap([{scenes: [{kind: 'images', images: [composeKey]}]}]));
  assert.equal(composeAssets[0].json.compose, 'blur916');
  assert.deepEqual([composeAssets[0].json.fit_w, composeAssets[0].json.fit_h, composeAssets[0].json.pad_x, composeAssets[0].json.pad_y], [660, 660, 30, 310]);
  const missingProvenance = JSON.parse(JSON.stringify(fiveSpec)); delete missingProvenance.product_images_review.assets;
  await assert.rejects(() => runGuard(missingProvenance), /BLOCKED_ASSET_REVIEW/);
  const invalidCrop = JSON.parse(JSON.stringify(fiveSpec)); invalidCrop.scenes[2].images = ['https://example.com/grid.png#tts_crop=0,0,0,200'];
  await assert.rejects(() => runGuard(invalidCrop), /BLOCKED_IMAGES/);
  const pendingSelector = name => wrap(name === 'Load Products' ? [fiveProduct] : [{reel_key: 'pre_test_product_v9', status: 'queued', spec_json: JSON.stringify(fiveSpec)}]);
  assert.deepEqual(await source.call({}, pendingSelector, {}), []);
  const historical = name => wrap(name === 'Load Products' ? [fiveProduct] : [{reel_key: 'pre_test_product_v9', status: 'rendered', spec_json: '{}'}]);
  assert.equal((await source.call({}, historical, {}))[0].json.reel_key, 'pre_test_product_v10');
  const ttsCode = code(factory, 'Generate TTS Segments');
  assert.ok(ttsCode.includes('https://ffmpeg.mafrapi.eu/api/tts/edge'));
  assert.ok(ttsCode.includes('de-DE-FlorianMultilingualNeural'));
  const calls = [];
  const tts = new AsyncFunction('$', '$env', 'setTimeout', ttsCode);
  const result = await tts.call({helpers: {
    httpRequest: async request => {
      calls.push(request);
      if (request.method === 'POST' && request.url.endsWith('/api/tts/edge')) return {voice_url: 'https://ffmpeg.mafrapi.eu/temp/test.mp3'};
      if (request.method === 'GET' && request.url.endsWith('test.mp3')) return Buffer.alloc(5000, 1);
      throw new Error('Unexpected network call: ' + request.url);
    },
    prepareBinaryData: async (data, fileName, mimeType) => ({fileName, mimeType, size: data.length})
  }}, name => name === 'Build Reel Spec' ? wrap([validSpec()]) : wrap([[]]), {}, (fn, ms) => setTimeout(fn, ms).unref());
  assert.equal(result.length, 5);
  assert.ok(result.every(i => i.binary.voice.mimeType === 'audio/mpeg'));
  assert.equal(calls.filter(c => c.method === 'POST').length, 5);
  assert.ok(calls.filter(c => c.method === 'POST').every(c => JSON.parse(c.body).voice === 'de-DE-FlorianMultilingualNeural'));
  const notice = factory.nodes.find(n => n.name === 'Send Telegram Notice').parameters.text;
  assert.equal(factory.nodes.find(n => n.name === 'Send Telegram Notice').parameters.additionalFields.parse_mode, 'HTML');
  assert.equal(builder.nodes.find(n => n.name === 'Send Telegram Note').parameters.additionalFields.parse_mode, 'HTML');
  const note = builder.nodes.find(n => n.name === 'Send Telegram Note').parameters.text;
  const noteText = new Function('$json', '$', 'return (' + note.slice(3, -2) + ');')({reel_key: 'pre_test_product_v4'}, () => wrap([{product_name: 'A & B <test>'}]));
  assert.ok(noteText.includes('pre_test_product_v4') && noteText.includes('A &amp; B &lt;test&gt;'));
  assert.ok(!noteText.includes('undefined') && !noteText.includes('A & B <test>'));
  const receipt = {queue_reel_key: 'test_reel', product_id: 'test_product', pack_quantity: 'Variante & <test> prüfen', zernio_post_id: 'test_post', final_video_url: 'https://example.test/reel.mp4'};
  const noticeText = new Function('$', 'return (' + notice.slice(3, -2) + ');')(name => wrap([name === 'Validate Draft Receipt' ? receipt : {de_product_id: '123456'}]));
  assert.ok(noticeText.includes('test_reel') && noticeText.includes('test_product') && noticeText.includes('123456'));
  assert.ok(noticeText.includes(receipt.final_video_url) && noticeText.includes('Variante &amp; &lt;test&gt; prüfen'));
  assert.ok(!noticeText.includes('undefined') && !noticeText.includes('(1 Packung)'));
  console.log('Presenter workflow regression tests passed: guards, gallery review, hook variants, grammar-term propagation, five mocked Edge segments, and Telegram field preservation. No external calls.');
}
main().catch(error => { console.error(error); process.exitCode = 1; });
