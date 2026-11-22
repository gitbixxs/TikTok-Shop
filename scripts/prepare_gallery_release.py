import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "gallery_release_20261122"
SNAPSHOTS = {
    "tts01": "C:/Users/ADMINI~1/AppData/Local/Temp/devin.exe-overflows/f42d3397/content.txt",
    "tts05": str(ROOT / "n8n_workflows/TTS_05_Presenter_Reel_Factory.json"),
    "tts06": str(ROOT / "n8n_workflows/TTS_06_Presenter_Spec_Builder.json"),
}


def main():
    OUT.mkdir(exist_ok=False)
    metadata = {}
    for label, path in SNAPSHOTS.items():
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        workflow = data.get("workflow", data)
        metadata[label] = {key: workflow.get(key) for key in ("id", "versionId", "activeVersionId", "connections")}
        for node in workflow["nodes"]:
            code = node.get("parameters", {}).get("jsCode")
            if code is not None:
                name = "".join(c if c.isalnum() else "_" for c in node["name"])
                (OUT / (label + "_" + name + ".js")).write_text(code, encoding="utf-8")
            if label == "tts01" and any(term in node["name"] for term in ["Approval", "Status", "Compatibility"]):
                metadata.setdefault("approval_nodes", []).append(node)
    (OUT / "metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"directory": str(OUT), "code_files": len(list(OUT.glob('*.js')))}))


def assemble():
    for label in ("tts05", "tts06"):
        workflow = json.loads(Path(SNAPSHOTS[label]).read_text(encoding="utf-8"))
        for node in workflow["nodes"]:
            name = "".join(c if c.isalnum() else "_" for c in node["name"])
            source = OUT / (label + "_" + name + ".js")
            if source.exists() and "jsCode" in node.get("parameters", {}):
                node["parameters"]["jsCode"] = source.read_text(encoding="utf-8")
        if label == "tts05":
            fetch = next(n for n in workflow["nodes"] if n["name"] == "Fetch Asset Binary")
            fetch["parameters"]["url"] = "={{ $json.source_url }}"
            if not any(n['name'] == 'Crop Reviewed Shop Motif' for n in workflow['nodes']):
                workflow["nodes"].append({"id": "a2d62691-9b36-4ea4-9b64-1164b64019ed", "name": "Crop Reviewed Shop Motif", "type": "n8n-nodes-base.editImage", "typeVersion": 2, "position": [1008, 288], "parameters": {"operation": "crop", "dataPropertyName": "asset", "width": "={{ $('Collect Image Assets').item.json.crop[2] }}", "height": "={{ $('Collect Image Assets').item.json.crop[3] }}", "positionX": "={{ $('Collect Image Assets').item.json.crop[0] }}", "positionY": "={{ $('Collect Image Assets').item.json.crop[1] }}", "options": {"destinationKey": "asset", "format": "png", "fileName": "reviewed_shop_motif.png"}}})
            workflow["connections"]["Fetch Asset Binary"]["main"][0] = [{"node": "Crop Reviewed Shop Motif", "type": "main", "index": 0}]
            workflow["connections"]["Crop Reviewed Shop Motif"] = {"main": [[{"node": "Store Asset", "type": "main", "index": 0}]]}
        else:
            notice = next(n for n in workflow["nodes"] if n["name"] == "Send Telegram Note")
            notice["parameters"]["text"] = "={{ 'Neue Presenter-Spec: ' + $json.reel_key + '\\nProdukt: ' + $('Build Presenter Spec Row').first().json.product_name + '\\nGalerie: 3–5 freigegebene DE-Motive. Nächster Produktionsslot verarbeitet die Queue mit Live-Quota-Prüfung.' }}"
        notice_name = 'Send Telegram Notice' if label == 'tts05' else 'Send Telegram Note'
        notice = next(n for n in workflow['nodes'] if n['name'] == notice_name)
        text = notice['parameters']['text']
        if ".replace(/&/g" not in text:
            notice['parameters']['text'] = "={{ (" + text[3:-2].strip() + ").replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;') }}"
        notice['parameters']['additionalFields'] = {'appendAttribution': False, 'parse_mode': 'HTML'}
        workflow["settings"]["timezone"] = "Europe/Berlin"
        with (OUT / ("proposed_" + label + ".json")).open("w", encoding="utf-8") as output:
            json.dump(workflow, output, ensure_ascii=False, indent=2)
    print("Assembled proposed presenter workflows; schedule configuration preserved")


def assemble_radar():
    workflow = json.loads(Path(SNAPSHOTS['tts01']).read_text(encoding='utf-8'))['workflow']
    nodes = {n['name']: n for n in workflow['nodes']}
    def add(name, kind, version, parameters, position):
        node = {'id': __import__('uuid').uuid4().hex, 'name': name, 'type': 'n8n-nodes-base.' + kind, 'typeVersion': version, 'parameters': parameters, 'position': position}
        workflow['nodes'].append(node)
        nodes[name] = node
        return node
    fetch = add('Fetch Exact DE Gallery', 'httpRequest', 4.5, {'method': 'POST', 'url': 'https://api.apify.com/v2/acts/memo23~tiktok-shop-scraper/run-sync-get-dataset-items?timeout=120&memory=256&maxTotalChargeUsd=0.03', 'authentication': 'predefinedCredentialType', 'nodeCredentialType': 'apifyApi', 'sendBody': True, 'specifyBody': 'json', 'jsonBody': "={{ JSON.stringify({productUrls: [$json.tiktok_shop_url], region: 'DE', includeDetails: true, includeReviews: false, includeSalesTrend: false, maxItems: 1}) }}", 'options': {'timeout': 150000, 'response': {'response': {'responseFormat': 'json'}}}}, [1860, 480])
    fetch['credentials'] = {'apifyApi': {'id': 'N70IE3iHJGwljo2E', 'name': 'Apify account DS24'}}
    add('Prepare Exact DE Gallery', 'code', 2, {'mode': 'runOnceForEachItem', 'jsCode': (OUT / 'tts01_Prepare_Exact_DE_Gallery.js').read_text(encoding='utf-8')}, [2080, 480])
    add('Load Product For Approval', 'dataTable', 1.1, {'resource': 'row', 'operation': 'get', 'dataTableId': {'__rl': True, 'mode': 'id', 'value': 'WpSO5UjIegQz7I8H'}, 'returnAll': True, 'matchType': 'anyCondition', 'filters': {'conditions': [{'keyName': 'id', 'condition': 'eq', 'keyValue': '={{ $json.product_row_id }}'}, {'keyName': 'product_key', 'condition': 'eq', 'keyValue': '={{ $json.product_key }}'}]}}, [496, 736])
    add('Bind Gallery Approval', 'code', 2, {'mode': 'runOnceForAllItems', 'jsCode': (OUT / 'tts01_Bind_Gallery_Approval.js').read_text(encoding='utf-8')}, [720, 736])
    nodes['Parse Telegram 1-Click Approval']['parameters']['jsCode'] = (OUT / 'tts01_Parse_Gallery_Approval.js').read_text(encoding='utf-8')
    nodes['Insert New Trend Candidates Into tts_products']['parameters']['columns']['value']['product_images_json'] = '={{ $json.product_images_json }}'
    update = nodes['Update Product Status In tts_products']
    update['parameters']['columns']['value']['product_images_json'] = '={{ $json.product_images_json }}'
    update['onError'] = 'stopWorkflow'
    card = nodes['Send Telegram 1-Click Candidate Approval Card']
    card['parameters']['text'] = "={{ (JSON.parse($json.product_images_json).find(v => v && typeof v === 'object').card_text || ('PRODUKT- UND BILDERFREIGABE\\n' + $json.product_name + '\\nDE-Angebot: ' + $json.tiktok_shop_url + '\\nBitte die zugehörigen Galerie-Fotos oberhalb prüfen. Freigeben gilt für Produkt und alle Motive; unpassende Motive bitte pausieren.')).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;') }}"
    card['parameters']['inlineKeyboard'] = {'rows': [{'row': {'buttons': [{'text': label, 'additionalFields': {'callback_data': "={{ '" + cmd + "|' + $json.id + '|' + JSON.parse($json.product_images_json).find(v => v && typeof v === 'object').revision }}"}} for cmd, label in [('tts_gapprove', 'Produkt + Bilder freigeben'), ('tts_gwinner', 'Winner + Bilder freigeben'), ('tts_gpause', 'Pausieren / ablehnen')]]}}]}
    confirm = nodes['Confirm Status Change In Telegram']
    confirm['parameters'] = {'resource': 'message', 'operation': 'editMessageText', 'chatId': "={{ $('Bind Gallery Approval').first().json.chat_id }}", 'messageId': "={{ $('Bind Gallery Approval').first().json.message_id }}", 'text': "={{ $('Bind Gallery Approval').first().json.answer_text }}", 'replyMarkup': 'inlineKeyboard', 'inlineKeyboard': {'rows': []}, 'additionalFields': {'parse_mode': 'HTML'}}
    confirm['onError'] = 'stopWorkflow'
    connections = workflow['connections']
    for edge in connections['Verify DE Product And Reference Compatibility']['main'][0]:
        if edge['node'] == 'Insert New Trend Candidates Into tts_products':
            edge['node'] = 'Fetch Exact DE Gallery'
    def connect(source, target):
        connections[source] = {'main': [[{'node': target, 'type': 'main', 'index': 0}]]}
    connect('Fetch Exact DE Gallery', 'Prepare Exact DE Gallery')
    connect('Prepare Exact DE Gallery', 'Insert New Trend Candidates Into tts_products')
    connect('Parse Telegram 1-Click Approval', 'Load Product For Approval')
    connect('Load Product For Approval', 'Bind Gallery Approval')
    connect('Bind Gallery Approval', 'Update Product Status In tts_products')
    workflow['settings']['timezone'] = 'Europe/Berlin'
    (OUT / 'proposed_tts01.json').write_text(json.dumps(workflow, ensure_ascii=False, indent=2), encoding='utf-8')
    print('Assembled proposed radar and revision-bound product/gallery approval')


def audit_radar():
    current = json.loads(Path(SNAPSHOTS['tts01']).read_text(encoding='utf-8'))['workflow']
    active = json.loads(Path('C:/Users/ADMINI~1/AppData/Local/Temp/devin.exe-overflows/78e65cdd/content.txt').read_text(encoding='utf-8'))
    before = {n['name']: n for n in active['nodes']}
    after = {n['name']: n for n in current['nodes']}
    result = {'active_version': active['versionId'], 'saved_version': current['versionId'], 'added_nodes': sorted(after.keys() - before.keys()), 'removed_nodes': sorted(before.keys() - after.keys()), 'changed_nodes': [name for name in after.keys() & before.keys() if before[name] != after[name]], 'connections_differ': active['connections'] != current['connections'], 'node_names': list(after)}
    (OUT / 'radar_active_diff.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result))


def emit_table_code():
    updates = json.loads((OUT / 'table_updates.json').read_text(encoding='utf-8'))
    sources, records = [], []
    for update in updates:
        gallery = json.loads(update['product_images_json'])
        review = next(v for v in gallery if isinstance(v, dict))
        assets = review['assets']
        if [a['url'] for a in assets] != review['urls']:
            raise ValueError('Gallery asset order mismatch')
        packed = []
        for asset in assets:
            if asset['source_url'] not in sources:
                sources.append(asset['source_url'])
            packed.append({'source': sources.index(asset['source_url']), 'data': {k: v for k, v in asset.items() if k not in ('source_url', 'url', 'path', 'file')}})
        records.append({'product_key': update['product_key'], 'review': {k: v for k, v in review.items() if k not in ('urls', 'assets')}, 'assets': packed})
    code = 'const sources = ' + json.dumps(sources, ensure_ascii=False, indent=1) + ';\nconst records = ' + json.dumps(records, ensure_ascii=False, indent=1) + ';\n'
    code += "return records.map(r => {const assets = r.assets.map(v => {const source_url = sources[v.source]; return {...v.data, source_url, url: source_url + '#tts_crop=' + v.data.crop.join(',')};}); const urls = assets.map(a => a.url); const review = {...r.review, assets, urls}; return {json: {product_key: r.product_key, packshot_image_url: urls[0], product_images_json: JSON.stringify([...urls, review])}};});\n"
    (OUT / 'emit_gallery_table_updates.js').write_text(code, encoding='utf-8')
    (OUT / 'gallery_patch_data.json').write_text(json.dumps({'sources': sources, 'records': records}, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({'prepared_updates': len(records), 'source_urls': len(sources), 'code_bytes': len(code.encode())}))


def audit_final(rows_snapshot=None):
    probe = json.loads((OUT / 'live_tts05_probe.json').read_text(encoding='utf-8'))
    final = json.loads((ROOT / 'n8n_workflows/TTS_05_Presenter_Reel_Factory.json').read_text(encoding='utf-8'))
    temporary = {'One-Off Production Verification (2026-11-22 20:15)', 'Allow Only Verification Window'}
    before = {n['name']: n for n in probe['nodes'] if n['name'] not in temporary}
    after = {n['name']: n for n in final['nodes']}
    if before != after or len(after) != 45:
        raise ValueError('Runtime nodes differ from the clock-tested production version')
    def graph(w):
        return sorted((source, kind, output, e['node'], e['type'], e['index']) for source, kinds in w['connections'].items() if source not in temporary for kind, outputs in kinds.items() for output, edges in enumerate(outputs) for e in edges if e['node'] not in temporary)
    if graph(probe) != graph(final) or final['settings'] != probe['settings']:
        raise ValueError('Runtime graph/settings differ from clock-tested production')
    result = {'clock_tested_version': probe['activeVersionId'], 'final_active_version': final['activeVersionId'], 'runtime_nodes_and_graph_identical': True, 'only_temporary_timer_removed': True}
    if rows_snapshot:
        rows = json.loads(Path(rows_snapshot).read_text(encoding='utf-8'))['rows']
        prepared = {p['product_key']: p for p in json.loads((OUT / 'table_updates.json').read_text(encoding='utf-8'))}
        if {p['product_key'] for p in rows} != set(prepared):
            raise ValueError('Missing exact gallery table row')
        statuses = {}
        for row in rows:
            review = next(v for v in json.loads(row['product_images_json']) if isinstance(v, dict) and v.get('product_id') == row['product_key'])
            expected = next(v for v in json.loads(prepared[row['product_key']]['product_images_json']) if isinstance(v, dict))
            keys = ('url', 'pixel_sha256', 'source_sha256', 'crop')
            if review['urls'] != expected['urls'] or row['packshot_image_url'] != review['urls'][0] or review['source_url'] != row['tiktok_shop_url'] or review['de_product_id'] != expected['de_product_id'] or [[a[k] for k in keys] for a in review['assets']] != [[a[k] for k in keys] for a in expected['assets']]:
                raise ValueError('Actual table gallery differs from verified exact-listing motifs')
            statuses[row['product_key']] = {'review': review['status'], 'motifs': len(review['urls'])}
        result['gallery_reviews'] = statuses
    print(json.dumps(result))


def sync_published(snapshots):
    expected_ids = {'tts01': 'LS7wyhnaGW8nDfZl', 'tts05': 'U4KJpBjh3UUKyRHc', 'tts06': 'FqFKRu8U0oTPzuF4'}
    names = {'tts01': 'TTS_01_Product_And_Outlier_Radar', 'tts05': 'TTS_05_Presenter_Reel_Factory', 'tts06': 'TTS_06_Presenter_Spec_Builder'}
    for label, snapshot in zip(('tts01', 'tts05', 'tts06'), snapshots, strict=True):
        workflow = json.loads(Path(snapshot).read_text(encoding='utf-8-sig'))['workflow']
        if workflow['id'] != expected_ids[label] or not workflow['active'] or workflow['versionId'] != workflow['activeVersionId']:
            raise ValueError('Saved/active mismatch: ' + label)
        if workflow['settings'].get('timezone') != 'Europe/Berlin':
            raise ValueError('Timezone mismatch: ' + label)
        for node in workflow['nodes']:
            if node['type'].endswith('.scheduleTrigger') and node.get('disabled') is True:
                raise ValueError('Disabled production schedule: ' + label)
        fields = ('id', 'name', 'description', 'active', 'versionId', 'activeVersionId', 'nodes', 'connections', 'settings', 'tags', 'nodeGroups')
        exported = {key: workflow[key] for key in fields if key in workflow}
        temporary = label == 'tts05' and any(n['name'].startswith('One-Off Production Verification') for n in workflow['nodes'])
        target = OUT / 'live_tts05_probe.json' if temporary else ROOT / 'n8n_workflows' / (names[label] + '.json')
        target.write_text(json.dumps(exported, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(json.dumps({'workflow': label, 'version': workflow['versionId'], 'nodes': len(workflow['nodes']), 'temporary_probe': temporary, 'export': str(target)}))


def verify_drafts():
    snapshots = {'tts01': 'c1f69efd', 'tts05': 'cdc1e88f', 'tts06': '43d0b366'}
    for label, folder in snapshots.items():
        actual = json.loads(Path('C:/Users/ADMINI~1/AppData/Local/Temp/devin.exe-overflows/' + folder + '/content.txt').read_text(encoding='utf-8'))['workflow']
        expected = json.loads((OUT / ('proposed_' + label + '.json')).read_text(encoding='utf-8'))
        before = {n['name']: n for n in expected['nodes']}
        after = {n['name']: n for n in actual['nodes']}
        if set(before) != set(after):
            raise ValueError(label + ': unexpected node change')
        for name in before:
            if before[name]['parameters'] != after[name]['parameters'] or before[name].get('credentials') != after[name].get('credentials'):
                raise ValueError(label + ': parameter/credential mismatch at ' + name + ': ' + json.dumps({'expected': before[name]['parameters'], 'actual': after[name]['parameters']}, ensure_ascii=False))
        def graph(w):
            return sorted((source, kind, output, edge['node'], edge['type'], edge['index']) for source, kinds in w['connections'].items() for kind, outputs in kinds.items() for output, edges in enumerate(outputs) for edge in edges)
        if graph(actual) != graph(expected) or actual['settings'].get('timezone') != 'Europe/Berlin':
            raise ValueError(label + ': graph/timezone mismatch')
        (OUT / ('verified_draft_' + label + '.json')).write_text(json.dumps(actual, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({'workflow': label, 'draft': actual['versionId'], 'active': actual['activeVersionId'], 'nodes': len(after), 'parameters_credentials_graph': 'exact_match'}))


def stage_patch_data():
    import hashlib
    import requests
    body = (OUT / 'gallery_patch_data.json').read_bytes()
    session = requests.Session()
    session.trust_env = False
    response = session.post('https://ffmpeg.mafrapi.eu/api/ffmpeg/store', files={'file': ('reviewed_gallery_patch.json', body, 'application/json')}, timeout=(10, 40), allow_redirects=False)
    response.raise_for_status()
    receipt = response.json()
    if not receipt.get('ok') or not receipt.get('file_url', '').startswith('https://ffmpeg.mafrapi.eu/temp/'):
        raise ValueError('Invalid metadata staging receipt')
    fetched = session.get(receipt['file_url'], timeout=(10, 30), allow_redirects=False)
    fetched.raise_for_status()
    if fetched.content != body:
        raise ValueError('Staged data differs from prepared data')
    receipt['sha256'] = hashlib.sha256(body).hexdigest()
    (OUT / 'table_patch_stage_receipt.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
    print(json.dumps(receipt))


if __name__ == "__main__":
    import sys
    if "--assemble" in sys.argv:
        assemble()
    elif "--assemble-radar" in sys.argv:
        assemble_radar()
    elif "--audit-radar" in sys.argv:
        audit_radar()
    elif "--emit-table-code" in sys.argv:
        emit_table_code()
    elif "--stage-table-data" in sys.argv:
        stage_patch_data()
    elif "--verify-drafts" in sys.argv:
        verify_drafts()
    elif "--sync-published" in sys.argv:
        sync_published(sys.argv[sys.argv.index('--sync-published') + 1:])
    elif "--audit-final" in sys.argv:
        audit_final(*sys.argv[sys.argv.index('--audit-final') + 1:])
    else:
        main()
