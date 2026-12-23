export function build(){
const V='/assets/v2/',mark=`<span class="gold-mark" data-gold><img src="${V}brand/bs-crystal-header-poster.webp" alt="" width="192" height="192" decoding="async"></span>`;
const links=p=>[['/#how','How it works'],['/methodology','Method'],['/#coaching','Coaching'],['/foundation-01','Foundation 01'],['/#zaak','Zaak'],['/open','Open Sessions']].map(([h,t])=>`<a href="${h}"${h===p?' aria-current="page"':''}>${t}</a>`).join('');
const page=(path,title,desc,main,cta)=>`<!doctype html>
<html lang="en-AU">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>${title}</title>
<meta name="description" content="${desc}">
<meta name="theme-color" content="#050508">
<link rel="canonical" href="https://baselinestrength.com${path}">
<link rel="icon" href="${V}brand/v1/favicon-20261217.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="${V}brand/v1/apple-touch-icon-20261217.png">
<link rel="manifest" href="/site.webmanifest">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Baseline Strength">
<meta property="og:title" content="${title}">
<meta property="og:description" content="${desc}">
<meta property="og:url" content="https://baselinestrength.com${path}">
<meta property="og:image" content="https://baselinestrength.com${V}brand/bs-og-home-20261218.jpg">
<meta name="twitter:card" content="summary_large_image">
<link rel="preload" href="${V}fonts/barlow-condensed-700-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="${V}bs-20261218.css">
<link rel="stylesheet" href="${V}bs-20261219-final.css">
<link rel="stylesheet" href="${V}bs-crystal-header-20261219.css">
<link rel="stylesheet" href="${V}bs-adapt-20261223.css">
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="top">
  <div class="wrap">
    <a class="wm" href="/" aria-label="Baseline Strength home">${mark}<span class="crystal-wordmark" aria-hidden="true">BASELINE<span>STRENGTH</span></span></a>
    <nav class="nav main" aria-label="Primary">${links(path)}<a class="btn solid" href="${cta[0]}">${cta[1]}</a></nav>
    <details class="menu"><summary aria-label="Menu">Menu</summary><nav aria-label="Primary (mobile)">${links(path)}<a class="btn solid" href="${cta[0]}">${cta[1]}</a></nav></details>
  </div>
</header>
<main id="main">
${main}
</main>
<footer>
  <div class="wrap">
    <span class="wm crystal-footer"><img class="crystal-static" src="${V}brand/bs-crystal-header-poster.webp" width="192" height="192" alt="" loading="lazy"><span class="crystal-wordmark">BASELINE<span>STRENGTH</span></span></span>
    <span>Strength built to last.</span>
    <span><a href="/methodology">Method</a> · <a href="/foundation-01">Foundation 01</a> · <a href="/open">Open Sessions</a> · © <span id="year">2026</span> Baseline Strength</span>
  </div>
</footer>
<script src="${V}bs-20261218.js" defer></script>
<script src="${V}bs-adapt-20261223.js" defer></script>
</body>
</html>
`;
const hero=(k,h,l,acts)=>`<section class="page-hero" aria-labelledby="t"><div class="wrap"><p class="kick">${k}</p><h1 id="t">${h}</h1><p class="lead">${l}</p><div class="acts">${acts}</div></div></section>`;
const head=(id,k,h,l)=>`<div class="head"><div><p class="kick">${k}</p><h2 id="${id}">${h}</h2></div><p class="lead">${l}</p></div>`;
const cards=a=>`<div class="themes">${a.map(([h,p])=>`<div><h3>${h}</h3><p>${p}</p></div>`).join('')}</div>`;
const note='New clients complete pre-exercise screening before coaching begins. Baseline Strength provides exercise programming and general fitness coaching; it is not physiotherapy, medical diagnosis or medical treatment.';

const method=page('/methodology','Built to adapt | How Baseline Strength coaching changes with you','How Baseline Strength sets your starting point, reviews your training and adjusts your program as you progress.',
hero('The method','Built <em>to adapt.</em>','Your program starts with your history, your schedule and how you recover. As those change, the program changes too.','<a class="btn solid" href="/#enquire">Book a free consultation <span aria-hidden="true">→</span></a><a class="btn" href="/foundation-01">See Foundation 01</a>')+`
<section aria-labelledby="two"><div class="wrap">${head('two','Two halves','Find the start. Then keep adjusting.','The first half sets a starting point you can train from. The second keeps the plan honest once real life gets involved.')}
<div class="pair">
<article><h3>Establish your baseline</h3><p>We talk through your goals, training history and what gets in the way. Then we look at how you move now and which positions and loads you can control.</p><p class="look">You finish with a starting point, not a pass or fail.</p></article>
<article><h3>Adapt with purpose</h3><p>We compare what was planned with what happened. If the plan still fits, it stays. If it doesn't, we change the part that needs changing.</p><p class="look">Review, adjust, progress. Then repeat.</p></article>
</div></div></section>
<section aria-labelledby="rev" style="padding-top:0"><div class="wrap">${head('rev','What gets reviewed','Missed reps get looked at, not ignored.','A missed rep or a skipped session tells us something. These are the things we check before changing your plan.')}
${cards([['Work completed','The sets, reps and loads you did, next to what was planned.'],['Missed reps','Where the set broke down, and whether load, fatigue or setup was the reason.'],['Technique','Whether your positions held as the weight went up.'],['Effort','How hard the work felt compared with how hard it was meant to feel.'],['Recovery','Sleep, soreness and how ready you were for the next session.'],['Your week','The time you really had, so the plan fits the days you can train.']])}
</div></section>
<section aria-labelledby="chg" style="padding-top:0"><div class="wrap">${head('chg','What can change','Change what needs it. Keep what works.','Progress is easier to read when the whole program doesn\'t move at once.')}
<ul class="aclo"><li><b>Load</b><span>add, hold or take some off</span></li><li><b>Volume</b><span>more or fewer hard sets</span></li><li><b>Exercise</b><span>a variation that suits you better</span></li><li><b>Pace</b><span>a longer or shorter build</span></li></ul>
<div class="notes"><p>Every remote coaching option includes a weekly check-in by email or text. The Baseline Build and Elite Resilience add program updates every four weeks. <a href="/#coaching">Compare coaching options</a>.</p><p>${note}</p></div>
<div class="open-band"><div><p class="kick">Start here</p><h3>Tell me where you're starting from.</h3><p>The first consultation is free, with no obligation to continue.</p></div><a class="btn solid" href="/#enquire">Book a free consultation</a></div>
</div></section>`,['/#enquire','Free consult']);

const f01=page('/foundation-01','Foundation 01 | Four-week personal training sponsorship, Mount Waverley','Foundation 01 is a four-week personal training sponsorship with Baseline Strength in Mount Waverley. Read how it works and apply.',
hero('Sponsorship · Mount Waverley','Foundation 01','A four-week personal training sponsorship, coached in person by Zaak Nicholls in Mount Waverley.','<a class="btn solid" href="#enquire">Apply for Foundation 01 <span aria-hidden="true">→</span></a><a class="btn" href="/methodology">Read the method</a>')+`
<section aria-labelledby="wk"><div class="wrap">${head('wk','Four weeks','Enough time to build a proper starting point.','The four weeks follow the same method as every other Baseline Strength program. What you do inside them depends on you.')}
<div class="trio"><article><p class="kick">First</p><h3>Establish</h3><p>Screening, a conversation about your goals and history, and a look at how you move now.</p></article><article><p class="kick">Then</p><h3>Build</h3><p>Coached training at a level you can control, adjusted as we see how you respond.</p></article><article><p class="kick">To finish</p><h3>Review</h3><p>What changed, what to keep working on, and what a sensible next step looks like.</p></article></div>
</div></section>
<section aria-labelledby="kn" style="padding-top:0"><div class="wrap">${head('kn','Before you apply','What to know first.','You don\'t need lifting experience. You do need to be able to train in person for the full four weeks.')}
<ul class="cred"><li><b>Where</b><span>In person, Mount Waverley, Victoria.</span></li><li><b>How long</b><span>Four weeks. The sponsorship ends when the four weeks do.</span></li><li><b>Dates</b><span>Session times are agreed with you before anything starts.</span></li><li><b>Applying</b><span>An application isn't a guaranteed place. I read each one and reply personally.</span></li><li><b>Afterwards</b><span>You can carry on with paid coaching if you want to. You don't have to.</span></li></ul>
<div class="notes"><p>${note}</p></div></div></section>
<section id="enquire" aria-labelledby="ap"><div class="wrap enq"><div><p class="kick">Apply</p><h2 id="ap">Apply for Foundation 01.</h2><p class="lead" style="margin-top:16px">Tell me what you'd like to work on, what training you've done, if any, and which days usually suit you.</p><p class="fnote">Please leave out detailed medical information. Screening is done separately.</p></div>
<form data-contact-form data-site="Foundation 01" novalidate>
<input type="hidden" name="interest" value="Foundation 01 sponsorship">
<div class="row2"><label>Name<input type="text" name="name" autocomplete="name" required></label><label>Email<input type="email" name="email" autocomplete="email" required></label></div>
<label>Phone <em>optional</em><input type="tel" name="phone" autocomplete="tel"></label>
<label>What would you like to work on?<textarea name="message" rows="6" required></textarea></label>
<label class="honey" aria-hidden="true">Website<input type="text" name="website" tabindex="-1" autocomplete="off"></label>
<div><button class="btn solid" type="submit">Send application <span aria-hidden="true">→</span></button></div>
<p class="status" role="status" aria-live="polite"></p>
<p class="fnote">Your details are sent directly to Baseline Strength and used only to respond to your application.</p>
</form></div></section>`,['#enquire','Apply']);

const css=`/* Built to Adapt pages, extended nav and gold-only header emblem. 23 Dec 2026 */
.gold-mark{position:relative;display:block;width:58px;height:58px;flex:0 0 58px;overflow:hidden}
.gold-mark img{display:block;width:100%;height:100%;object-fit:contain}
.gold-mark video{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;transform:scale(1.2);opacity:0;transition:opacity .45s linear}
.gold-mark.live{mix-blend-mode:screen}
.gold-mark.live img{visibility:hidden}
.gold-mark video.on{opacity:1}
.nav{gap:22px}
.nav a[aria-current]{color:var(--gold)}
@media (min-width:901px) and (max-width:1160px){.top .nav.main{display:none}.menu{display:block}}
.page-hero{background:radial-gradient(ellipse at 80% 30%,#1b1d1f,#050508 62%);border-bottom:1px solid #453b2d;padding-block:clamp(56px,9vw,120px)}
.page-hero h1{font-size:clamp(54px,9vw,132px);line-height:.88}
.page-hero h1 em{font-style:normal;color:#e4c88b}
.page-hero .lead{margin:24px 0 0;max-width:52ch}
.pair,.trio{display:grid;gap:12px;grid-template-columns:repeat(2,minmax(0,1fr))}
.trio{grid-template-columns:repeat(3,minmax(0,1fr))}
.pair article,.trio article{background:#14171c;border:1px solid #2d3036;border-radius:6px;padding:clamp(22px,3vw,40px)}
.pair h3,.trio h3{font-size:clamp(30px,3.2vw,44px);margin-bottom:14px;color:#f1e8d5}
.pair p,.trio p{color:var(--muted);margin-bottom:0}
.trio .kick{color:var(--goldtext);margin-bottom:12px}
.pair .look{margin-top:16px;color:#dfd8c6}
.notes a{color:var(--goldtext)}
.open-band{margin-top:clamp(32px,5vw,56px)}
.open-band p:last-child{margin:10px 0 0;color:var(--muted)}
.enq .lead+.fnote{margin-top:16px}
@media (max-width:760px){.pair,.trio{grid-template-columns:1fr}}
@media (max-width:560px){.gold-mark{width:48px;height:48px;flex-basis:48px}.page-hero .btn{width:100%;justify-content:center}}
`;
const js=`/* Header emblem: loops the gold-only opening (0.5 to 2.2 s) of the approved Veo reveal, cross-fading two players.
   The static emblem stays under reduced motion, Save-Data, or if playback is refused. */
(() => {
  'use strict';
  const box = document.querySelector('[data-gold]'), c = navigator.connection;
  if (!box || matchMedia('(prefers-reduced-motion: reduce)').matches || (c && c.saveData)) return;
  const IN = 0.5, OUT = 2.2, FADE = 0.45;
  const make = () => { const v = document.createElement('video'); v.muted = true; v.playsInline = true; v.preload = 'auto'; v.tabIndex = -1; v.setAttribute('aria-hidden', 'true'); v.src = '/assets/v2/media/bs-reveal-v02c4-sq-20261218.mp4#t=' + IN; box.append(v); return v; };
  const vs = [make(), make()]; let i = 0, busy = false;
  const start = (v) => { v.currentTime = IN; return v.play(); };
  const tick = () => {
    const v = vs[i];
    if (!busy && v.currentTime >= OUT - FADE) {
      busy = true; const n = vs[1 - i];
      start(n).then(() => { n.classList.add('on'); v.classList.remove('on'); i = 1 - i; setTimeout(() => { v.pause(); busy = false; }, FADE * 1000); }).catch(() => { busy = false; });
    }
  };
  start(vs[0]).then(() => { vs[0].classList.add('on'); box.classList.add('live'); setInterval(tick, 40); }).catch(() => vs.forEach((v) => v.remove()));
})();
`;
const sitemap=`<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${[['','2026-12-23'],['methodology','2026-12-23'],['foundation-01','2026-12-23'],['open','2026-12-23']].map(([p,d])=>`  <url><loc>https://baselinestrength.com/${p}</loc><lastmod>${d}</lastmod></url>`).join('\n')}
</urlset>
`;
const worker=`// Pages router. /api/* form posts go to the baselinestrength-forms Worker (service binding FORMS), as before.
// "/" and "/open" get the new links and gold header emblem added to the unchanged stored page.
const html = { html: true };
const extra = '<a href="/methodology">Method</a><a href="/foundation-01">Foundation 01</a>';
const mark = ${JSON.stringify(mark)};
export default {
  async fetch(request, env) {
    const { pathname } = new URL(request.url), read = request.method === 'GET' || request.method === 'HEAD';
    if (pathname.startsWith('/api/') && !read) {
      if (!env.FORMS) return Response.json({ ok: false, message: 'Forms are switched off on this preview.' }, { status: 503 });
      return env.FORMS.fetch(request);
    }
    const res = await env.ASSETS.fetch(request);
    if (!read || res.status !== 200 || pathname.startsWith('/api/')) return res;
    return new HTMLRewriter()
      .on('head', { element(e) { e.append('<link rel="stylesheet" href="/assets/v2/bs-adapt-20261223.css"><script src="/assets/v2/bs-adapt-20261223.js" defer></script>', html); } })
      .on('header picture.crystal-brand', { element(e) { e.replace(mark, html); } })
      .on('header nav a[href="/open"]', { element(e) { e.before(extra, html); } })
      .on('footer a[href="/open"]', { element(e) { e.before('<a href="/methodology">Method</a> · <a href="/foundation-01">Foundation 01</a> · ', html); } })
      .transform(res);
  }
};
`;
return {'/methodology.html':method,'/foundation-01.html':f01,'/assets/v2/bs-adapt-20261223.css':css,'/assets/v2/bs-adapt-20261223.js':js,'/sitemap.xml':sitemap,'_worker.js':worker,'_routes.json':'{"version":1,"include":["/api/*","/","/open"],"exclude":[]}'};
}
