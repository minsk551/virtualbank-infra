"""Fresh automated Chromium context; no user browser profile or credential output."""
import json,os
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
cfg=json.loads(Path(os.environ['VB_TEST_CONFIG']).read_text())
fixture=json.loads((Path(cfg['run'])/'fixture.json').read_text())
url=os.environ['VB_BROWSER_URL'];user=fixture['users'][18]
checks=[]
with sync_playwright() as p:
 launch={'headless':True}
 if os.environ.get('VB_BROWSER_EXECUTABLE'):launch['executable_path']=os.environ['VB_BROWSER_EXECUTABLE']
 browser=p.chromium.launch(**launch)
 browser_version=browser.version
 context=browser.new_context(ignore_https_errors=True,viewport={'width':1280,'height':900})
 page=context.new_page();errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
 page.goto(url,wait_until='networkidle')
 page.locator('#login-id').fill(user['login_id']);page.locator('#password').fill(user['password']);page.locator('#login-form button').click()
 page.locator('#bank-panel').wait_for(state='visible');expect(page.locator('#accounts article')).to_have_count(2)
 assert page.locator('#password').input_value()==''
 cookies=context.cookies();auth=next(x for x in cookies if x['name']=='__Host-vb_auth')
 assert auth['secure'] and auth['httpOnly'] and auth['sameSite']=='Strict'
 assert '__Host-vb_auth' not in page.evaluate('document.cookie')
 checks.extend(['login_accounts','secure_httponly_strict_cookie','password_input_cleared'])
 page.on('dialog',lambda dialog:dialog.accept())
 page.locator('#to-account').fill(fixture['users'][19]['accounts'][0]['account_number']);page.locator('#amount').fill('1000')
 page.locator('#send-transfer').click();expect(page.locator('#transfer-result')).to_contain_text('이체 완료')
 checks.append('transfer_history_refresh')
 # Let the server commit, then drop only the response. No service/VM is stopped.
 def lose_response(route):
  route.fetch();route.abort('failed')
 page.route('**/api/v1/transfers',lose_response)
 page.locator('#amount').fill('1001');page.locator('#send-transfer').click()
 expect(page.locator('#transfer-result')).to_contain_text('연결이 끊어져')
 assert page.locator('#send-transfer').is_disabled()
 before=page.evaluate("JSON.parse(sessionStorage.getItem('vb.pending')).key")
 page.unroute('**/api/v1/transfers',lose_response);page.reload(wait_until='networkidle')
 page.locator('#pending-panel').wait_for(state='visible');assert page.evaluate("JSON.parse(sessionStorage.getItem('vb.pending')).key")==before
 page.locator('#check-result').click();expect(page.locator('#transfer-result')).to_contain_text('이체 완료')
 assert page.evaluate("sessionStorage.getItem('vb.pending')") is None
 checks.extend(['committed_response_loss_pending','pending_key_survives_reload','by_key_resolves_without_new_transfer'])
 # Unknown by-key keeps the same pending record and never enables a new transfer.
 page.route('**/api/v1/transfers',lambda route:route.abort('failed'))
 page.locator('#to-account').fill(fixture['users'][19]['accounts'][0]['account_number']);page.locator('#amount').fill('1002');page.locator('#send-transfer').click()
 expect(page.locator('#transfer-result')).to_contain_text('연결이 끊어져')
 key=page.evaluate("JSON.parse(sessionStorage.getItem('vb.pending')).key")
 page.locator('#check-result').click();expect(page.locator('#transfer-result')).to_contain_text('아직')
 assert page.locator('#send-transfer').is_disabled();assert page.evaluate("JSON.parse(sessionStorage.getItem('vb.pending')).key")==key
 page.unroute('**/api/v1/transfers');page.locator('#retry-transfer').click();expect(page.locator('#transfer-result')).to_contain_text('이체 완료')
 checks.extend(['unknown_by_key_preserves_key','manual_same_key_retry'])
 page.locator('#logout').click();page.locator('#login-panel').wait_for(state='visible')
 assert not any(c['name']=='__Host-vb_auth' and c['value'] for c in context.cookies())
 checks.append('logout_cookie_removed')
 page.set_viewport_size({'width':390,'height':844})
 assert page.evaluate('document.documentElement.scrollWidth<=window.innerWidth')
 assert page.locator('#products article').count()==2;assert not errors
 checks.extend(['mobile_no_horizontal_overflow','public_products','no_browser_js_errors'])
 context.close();browser.close()
print(json.dumps({'status':'PASS','browser':'Google Chrome via Playwright' if os.environ.get('VB_BROWSER_EXECUTABLE') else 'Playwright Chromium','browser_version':browser_version,'tls':'ephemeral self-signed; ignore_https_errors in fresh test context only; Node HTTPS tests verify CA','checks':checks,'count':len(checks)}))
