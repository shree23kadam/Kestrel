from playwright.sync_api import sync_playwright
from pathlib import Path
import base64
s=Path("index.html").read_text(encoding="utf8").replace('__KESTREL_LOGO__','data:image/svg+xml;base64,'+base64.b64encode(Path('Browser/wordmark.svg').read_bytes()).decode())
for k,n in [('TEXT','Regular'),('SEMIBOLD','SemiBold')]:
 s=s.replace('__KESTREL_'+k+'_FONT__',base64.b64encode(Path('Browser/fonts/BarlowSemiCondensed-'+n+'.ttf').read_bytes()).decode())
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge')
 page=b.new_page()
 page.set_content(s)
 page.evaluate("state.links=[{name:'test'}];state.output='auto';state.folder='test';state.protection='strict';edit();document.fonts.ready")
 for w,h in [(800,600),(850,640),(1024,720),(1280,720),(1920,1080)]:
  page.set_viewport_size(dict(width=w,height=h))
  print(w,page.evaluate("""()=>{let a=$('modal'),l=document.querySelector('.wordmark'),b=$('submit');b.scrollIntoView();return [a.scrollWidth-a.clientWidth,b.getBoundingClientRect().bottom<=innerHeight,l.offsetWidth,l.getBoundingClientRect().right-l.closest('aside').getBoundingClientRect().right]}"""))
 page.evaluate("$('skipScan').checked=true;closeDialog();edit()")
 print('reset',page.evaluate("[$('skipScan').checked,$('jobProtection').value]"))
 page.evaluate("$('mode').value='zip';modeChanged();showFiles({entries:[['a',1024],['b',2048]],size:4096,read:200});")
 for mode in ['strict','standard']:
  page.select_option('#jobProtection',mode)
  print(mode,page.locator('#estimate').text_content())
 page.fill('#url','https://example.org/a')
 page.check('#skipScan')
 page.fill('#url','https://example.org/a\nhttps://example.org/b')
 print('batch',page.evaluate("[$('skipScan').checked,$('skipScan').disabled]"))
 assert not page.is_checked('#skipScan') and page.is_disabled('#skipScan')
 b.close()
