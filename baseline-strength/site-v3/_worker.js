// Pages router. /api/* form posts go to the baselinestrength-forms Worker (service binding FORMS), as before.
// "/" and "/open" get the new links and gold header emblem added to the unchanged stored page.
const html = { html: true };
const extra = '<a href="/methodology">Method</a><a href="/foundation-01">Foundation 01</a>';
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
    return new HTMLRewriter()
      .on('head', { element(e) { e.append('<link rel="stylesheet" href="/assets/v2/bs-adapt-20261223.css"><script src="/assets/v2/bs-adapt-20261223.js" defer></script>', html); } })
      .on('header picture.crystal-brand', { element(e) { e.replace(mark, html); } })
      .on('header nav a[href="/open"]', { element(e) { e.before(extra, html); } })
      .on('footer a[href="/open"]', { element(e) { e.before('<a href="/methodology">Method</a> · <a href="/foundation-01">Foundation 01</a> · ', html); } })
      .transform(res);
  }
};
