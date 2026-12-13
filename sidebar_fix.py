from flask import request

# These two pages get their sidebar buttons added by the browser later,
# so the script must always be added to them.
ALWAYS = ("/student-home", "/student-dashboard")

SCRIPT = """
<script id="sidebar-fix">
(function () {
  var items = [
    ['Home', '\\uD83C\\uDFE0', '/student-home'],
    ['Dashboard', '\\uD83D\\uDCCA', '/student-dashboard'],
    ['Attendance', '\\uD83D\\uDCC5', '/attendance'],
    ['Marks', '\\uD83C\\uDF93', '/marks'],
    ['Certificates', '\\uD83C\\uDFC6', '/certificates'],
    ['Leave', '\\uD83D\\uDCDD', '/leave'],
    ['Exams', '\\uD83D\\uDCCB', '/exam_schedule'],
    ['Hall Ticket', '\\uD83C\\uDFAB', '/exam_schedule#hall'],
    ['Events', '\\uD83C\\uDF89', '/events']
  ];

  function has(el, word) { return el.textContent.indexOf(word) >= 0; }

  function run() {
    // the sidebar is the block that holds the Certificates (or Dashboard) link
    var all = Array.prototype.slice.call(document.querySelectorAll('a'));
    var cert = all.filter(function (a) { return has(a, 'Certificates'); })[0]
            || all.filter(function (a) { return has(a, 'Dashboard'); })[0];
    if (!cert) return;
    var box = cert.parentNode;
    while (box && box !== document.body && !(has(box, 'Home') && has(box, 'Dashboard'))) box = box.parentNode;
    if (!box || box === document.body) return;
    var links = Array.prototype.slice.call(box.querySelectorAll('a'));
    var here = location.pathname;
    if (here === '/exam_schedule' && location.hash === '#hall') here += '#hall';
    var sample = links.filter(function (a) { return a.getAttribute('href') !== here && !a.classList.contains('on') && !a.classList.contains('active'); })[0] || cert;
    var active = box.querySelector('a.active') ? 'active' : 'on';

    var made = items.map(function (it) {
      var a = links.filter(function (x) { return has(x, it[0]); })[0];
      if (!a) {
        a = sample.cloneNode(true);
        a.removeAttribute('id');
        a.removeAttribute('onclick');
        var icon = a.firstElementChild || document.createElement('span');
        icon.textContent = it[1];
        a.textContent = '';
        a.appendChild(icon);
        a.appendChild(document.createTextNode(it[0]));
      }
      a.setAttribute('href', it[2]);
      a.classList.toggle(active, it[2] === here);
      a.hidden = false;
      a.style.setProperty('display', 'flex', 'important');
      a.style.setProperty('visibility', 'visible', 'important');
      a.style.setProperty('flex-shrink', '0');
      return a;
    });
    links.forEach(function (a) { if (made.indexOf(a) < 0) a.remove(); });
    var parent = cert.parentNode;
    made.forEach(function (a) { parent.appendChild(a); });

    // line under EDUTRACK on the Exams / Hall Ticket page
    var brand = box.querySelector('.brand');
    if (brand && location.pathname === '/exam_schedule') {
      brand.style.borderBottom = '1px solid rgba(255,255,255,.25)';
      brand.style.margin = '0 14px 10px';
    }

    made.forEach(function (a, i) {
      a.onclick = function (e) {
        if (location.pathname === '/exam_schedule' && items[i][2].indexOf('/exam_schedule') === 0) {
          e.preventDefault();
          history.replaceState(null, '', items[i][2]);
          location.reload();
        }
      };
    });
  }
  if (document.readyState === 'complete') run();
  else window.addEventListener('load', run);
  document.addEventListener('DOMContentLoaded', run);
})();
</script>
"""


def setup(app):
    @app.after_request
    def fix_sidebar(resp):
        if (resp.mimetype != "text/html" or resp.direct_passthrough
                or request.path.startswith("/staff")):
            return resp
        html = resp.get_data(as_text=True)
        if 'id="sidebar-fix"' in html:
            return resp
        if request.path not in ALWAYS and "Certificates" not in html:
            return resp
        if "</body>" in html:
            head, tail = html.rsplit("</body>", 1)
            html = head + SCRIPT + "</body>" + tail
        else:
            html += SCRIPT
        resp.set_data(html)
        return resp