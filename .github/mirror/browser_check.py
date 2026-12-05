"""Exercise unmodified mirror page entry points using isolated, synthetic account and game responses."""
import asyncio, json, mimetypes, os, sys
from pathlib import Path
from urllib.parse import urlsplit,parse_qs,unquote
from playwright.async_api import async_playwright
root=Path(sys.argv[1]).resolve()
origin='http://127.0.0.1:38459'
api='api.tian-xiao.com'
placeholder='preview-login-required.webp'
pic='https://img.tian-xiao.com/fixture-private.webp'
row={'id':'card_fixture','title':'测试作品','tags':'PC','hasCloud':True,'hasExternal':False,'isPinned':False,'isFav':False,'resourceRevision':1,'images':[pic]}
catalog={'contractVersion':1,'schemaVersion':3,'format':'page-v1','siteRevision':999,'page':{'categories':[],'banner':[{'label':'活动','url':'assets/'+placeholder,'link':''}]},'categoryCounts':{'all':1},'pagination':{'total':1,'totalPages':1,'page':1,'pageSize':30},'resources':[row]}
fixture_poll={'id':'poll_test','title':'票选','description':'','status':'voting','creatorName':'测试员','entries':[{'id':'entry_test','title':'测试游戏','imageUrls':['p','p'],'imageUrl':'p','description':'简介','gameSize':'2 MB','votes':1,'mine':False}],'rules':{'choiceMode':'single','minChoices':1,'maxChoices':1,'resultsVisibility':'always','allowChange':True},'resultsVisible':True,'participantLimit':3,'myChoices':[],'myVotes':[],'serverNow':1,'voters':0,'votes':0}
async def main():
 async with async_playwright() as pw:
  browser=await pw.chromium.launch(executable_path=os.environ.get('MIRROR_TEST_CHROME'))
  for width in [1280,390]:
   ctx=await browser.new_context(viewport={'width':width,'height':850},has_touch=width<600,service_workers='block')
   await ctx.add_init_script("sessionStorage.setItem('TX_GATE_PASSED','1')")
   offline=False
   page=await ctx.new_page();page.set_default_timeout(6500);errors=[];private=[];original=[]
   page.on('pageerror',lambda e:errors.append(str(e)))
   async def route(r):
    u=urlsplit(r.request.url);path=u.path
    if u.hostname=='127.0.0.1':
     n=unquote(path.lstrip('/')) or 'index.html'
     if n=='catalog-fallback/manifest.json':
      return await r.fulfill(json={**catalog,'format':'catalog-snapshot-v1','snapshot':'0'*64,'pageSize':30,'groups':['all'],'total':1,'stride':10,'buckets':32})
     if n=='catalog-fallback/'+'0'*64+'/p/0/1.json':return await r.fulfill(json=[row])
     f=(root/n).resolve()
     if f.is_relative_to(root) and f.is_file():return await r.fulfill(body=f.read_bytes(),content_type=mimetypes.guess_type(n)[0] or 'application/octet-stream')
     return await r.fulfill(status=404,body='')
    if u.hostname!=api:
     if r.request.url.startswith(pic):original.append(r.request.url)
     return await r.abort()
    headers={'Access-Control-Allow-Origin':origin,'Access-Control-Allow-Headers':'Authorization,Content-Type','Access-Control-Allow-Methods':'GET,POST,OPTIONS'}
    if r.request.method=='OPTIONS':return await r.fulfill(status=200,headers=headers)
    def jsonr(d,status=200):return r.fulfill(status=status,headers=headers,json=d)
    if path=='/api/mirror/catalog':return await jsonr({} if offline else catalog,503 if offline else 200)
    if path=='/api/mirror/detail':return await jsonr({'success':True,'siteRevision':999,'metadata':{**row,'desc':'普通测试简介','images':[pic,pic]}})
    if path=='/api/polls':return await jsonr({'success':True,'polls':[{**fixture_poll,'entries':1,'rules':None}],'canCreate':False})
    if path=='/api/mirror/polls/detail':return await jsonr({'success':True,'poll':fixture_poll})
    if path=='/api/mirror/polls/carousel':return await jsonr({'success':True,'carousel':{'slides':[{'id':'slide_test','imageUrl':'p','revision':1}],'maxSlides':20,'canManage':False}})
    if path=='/api/mirror/preview':
     auth=r.request.headers.get('authorization');private.append((parse_qs(u.query)['kind'][0],auth))
     if auth!='Bearer fixture-valid':return await jsonr({'success':False},401)
     return await r.fulfill(headers={**headers,'Content-Type':'image/png'},body=(root/'assets/site-icons/cat-f881eec6c104-32.png').read_bytes())
    if path=='/api/account/session':return await jsonr({'success':True,'account':{'userId':'fixture','username':'测试'}})
    if path=='/api/user/me':return await jsonr({'success':True,'username':'测试','userId':'fixture'})
    if path=='/api/config':return await jsonr({'turnstileSiteKey':'test'})
    return await jsonr({'success':True,'comments':[],'favorites':[],'views':{},'count':0})
   async def verify_eventually(expr):
    for _ in range(100):
     if await page.evaluate(expr):return
     await asyncio.sleep(.06)
    raise AssertionError((expr,private,errors))
   await ctx.route('**/*',route)
   await page.goto(origin,wait_until='domcontentloaded')
   await page.wait_for_selector('#box .card-thumb img')
   thumb=page.locator('#box .card-thumb img').first
   await thumb.scroll_into_view_if_needed()
   assert placeholder in await thumb.get_attribute('src')
   await page.evaluate("openCardDetail(document.querySelector('#box .card'))")
   await page.wait_for_selector('.detail-gallery-stage img')
   assert await page.locator('.detail-gallery-stage img').count()==2
   await page.wait_for_timeout(200)
   assert not private and not original,(private,original)
   await page.evaluate("openResourcePreview(document.querySelector('.detail-gallery-stage img').src)")
   assert await page.locator('#userModal').evaluate("e=>e.classList.contains('show')")
   await page.evaluate("closeUserModal()")

   await page.evaluate("""() => {currentUser={sessionToken:'fixture-valid',username:'测试',userId:'fixture'};localStorage.setItem('tx_user',JSON.stringify(currentUser));updateUserEntryBtn()}""")
   await verify_eventually("Array.from(document.querySelectorAll('.detail-gallery-stage img')).some(i=>i.currentSrc.startsWith('blob:')&&i.naturalWidth===32)")
   assert ('resource','Bearer fixture-valid') in private and not original
   await page.evaluate("openResourcePreview(document.querySelector('.detail-gallery-stage img').src)")
   await verify_eventually("document.getElementById('previewImage').currentSrc.startsWith('blob:')")
   await page.evaluate("closeImagePreview()")
   assert not await page.evaluate("JSON.stringify(localStorage).includes('fixture-private.webp')")
   await page.evaluate("currentUser=null;localStorage.removeItem('tx_user');updateUserEntryBtn()")
   await verify_eventually("!document.querySelector('img[srcset^=\"blob:\"]')")
   requests=len(private)
   await page.goto(origin+'/polls.html?id=poll_test',wait_until='domcontentloaded')
   await page.wait_for_selector('.entry-cover');await page.locator('.entry-cover').scroll_into_view_if_needed()
   assert placeholder in await page.locator('.entry-cover').get_attribute('src')
   await page.locator('.entry-cover-open').first.click()
   await page.wait_for_selector('#candidateDetail .detail-gallery-stage img')
   assert placeholder in await page.locator('#candidateDetail .detail-gallery-stage img').first.get_attribute('src')
   assert requests==len(private) and not original
   await page.evaluate("localStorage.setItem('tx_user',JSON.stringify({sessionToken:'fixture-valid'}));MirrorPreviews.sync()")
   await verify_eventually("Array.from(document.querySelectorAll('#candidateDetail img')).some(i=>i.currentSrc.startsWith('blob:')&&i.naturalWidth===32)")
   assert ('poll','Bearer fixture-valid') in private
   await page.evaluate("localStorage.setItem('tx_user',JSON.stringify({sessionToken:'fixture-expired'}));MirrorPreviews.sync()")
   await verify_eventually("MirrorPreviews.locked() && !document.querySelector('img[srcset^=\"blob:\"]')")
   assert any(auth=='Bearer fixture-expired' for _,auth in private),private
   assert not original and not errors,(original,errors)
   # The offline guest is a separate visit. No request from the preceding
   # expired session should be counted as a request from this guest.
   await ctx.close()
   offline=True
   ctx=await browser.new_context(viewport={'width':width,'height':850},has_touch=width<600,service_workers='block')
   await ctx.add_init_script("""sessionStorage.setItem('TX_GATE_PASSED','1');
     localStorage.setItem('tianxiao_banner',JSON.stringify([{url:'https://img.tian-xiao.com/fixture-private.webp'}]));""")
   await ctx.route('**/*',route)
   page=await ctx.new_page()
   page.on('pageerror',lambda e:errors.append(str(e)))
   before=len(private)
   await page.goto(origin,wait_until='domcontentloaded')
   await page.wait_for_selector('#box .card-thumb img',timeout=12000)
   assert await page.locator('#box').get_attribute('data-catalog-source')=='snapshot'
   assert await page.locator('#box .card-thumb img').first.evaluate("e=>e.src.includes('preview-login-required.webp')")
   assert len(private)==before and not original,(private[before:],original)
   assert not errors,errors
   print(width,'PASS: guest cards, gallery, poll covers/detail, member preview and logout relock; private requests:',len(private),flush=True)
   await ctx.close()
  await browser.close()
if __name__=='__main__':asyncio.run(main())
