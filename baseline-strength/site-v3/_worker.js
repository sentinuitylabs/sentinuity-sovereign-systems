// Pages router. /api/* form posts go to the baselinestrength-forms Worker (service binding FORMS), as before.
// "/" and "/open" get the new links and gold header emblem added to the unchanged stored page. "/" also gets the
// "Built to adapt" section (#built-to-adapt), a summary of /methodology in the same wording. All pages get its nav link.
const html = { html: true }, css = '/assets/v2/bs-adapt-20261224.css';
const adaptLink = '<a href="/#built-to-adapt">Built to Adapt</a>';
const adapt = `<section id="built-to-adapt" aria-labelledby="adapt-title"><div class="wrap">
<div class="head"><div><p class="kick">The method</p><h2 id="adapt-title">Built <em>to adapt.</em></h2></div><p class="lead">Your program starts with your history, your schedule and how you recover. As those change, the program changes too.</p></div>
<div class="pair"><article><h3>Establish your baseline</h3><p>We talk through your goals, training history and what gets in the way. Then we look at how you move now and which positions and loads you can control.</p><p class="look">You finish with a starting point, not a pass or fail.</p></article>
<article><h3>Adapt with purpose</h3><p>We compare what was planned with what happened. If the plan still fits, it stays. If it doesn't, we change the part that needs changing.</p><p class="look">Review, adjust, progress. Then repeat.</p></article></div>
<ul class="aclo" aria-label="What can change in your program"><li><b>Load</b><span>add, hold or take some off</span></li><li><b>Volume</b><span>more or fewer hard sets</span></li><li><b>Exercise</b><span>a variation that suits you better</span></li><li><b>Pace</b><span>a longer or shorter build</span></li></ul>
<div class="acts"><a class="btn solid" href="#enquire">Book a free consultation <span aria-hidden="true">→</span></a><a class="btn" href="/methodology">See the full method</a></div>
</div></section>`;
const principles = '<a href="/principles">Principles</a> · <a href="/exercise-map">Exercise map</a> · ';
const extra = adaptLink + '<a href="/methodology">Method</a>', f01 = '<a href="/foundation-01">Foundation 01</a>';
const mark = "<span class=\"gold-mark\" data-gold><img src=\"/assets/v2/brand/bs-crystal-header-poster.webp\" alt=\"\" width=\"192\" height=\"192\" decoding=\"async\"></span>";
export default {
  async fetch(request, env) {
    const { pathname } = new URL(request.url), read = request.method === 'GET' || request.method === 'HEAD';
    if (pathname.startsWith('/api/') && !read) {
      if (!env.FORMS) return Response.json({ ok: false, message: 'Forms are switched off on this preview.' }, { status: 503 });
      return env.FORMS.fetch(request);
    }
    const res = await env.ASSETS.fetch(request);
    if (!read || res.status !== 200 || pathname.startsWith('/api/')) return res;
    const rw = new HTMLRewriter();
    if (pathname === '/methodology') rw.on('.page-hero .acts', { element(e) { e.append('<a class="btn" href="/principles">Read the 12 principles</a>', html); } });
    if (['/methodology', '/foundation-01', '/principles', '/exercise-map'].includes(pathname)) return rw
      .on('footer a[href="/methodology"]', { element(e) { e.before(principles, html); } })
      .on('link[href="/assets/v2/bs-adapt-20261223.css"]', { element(e) { e.setAttribute('href', css); } })
      .on('header nav a[href="/methodology"]', { element(e) { e.before(adaptLink, html); } })
      .transform(res);
    if (pathname === '/') rw.on('div.dark-cut', { element(e) { e.before(adapt, html); } });
    return rw
      .on('head', { element(e) { e.append(`<link rel="stylesheet" href="${css}"><script src="/assets/v2/bs-adapt-20261223.js" defer></script>`, html); } })
      .on('header picture.crystal-brand', { element(e) { e.replace(mark, html); } })
      .on('header nav a[href$="#how"]', { element(e) { e.after(extra, html); } })
      .on('header nav a[href$="#coaching"]', { element(e) { e.after(f01, html); } })
      .on('footer a[href="/open"]', { element(e) { e.before(principles + '<a href="/methodology">Method</a> · <a href="/foundation-01">Foundation 01</a> · ', html); } })
      .transform(res);
  }
};
