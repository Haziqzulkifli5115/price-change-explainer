// No inline scripts (the CSP forbids them). All supplier and AI text is inserted with textContent, never as HTML.
(function () {
  const csrf = document.querySelector('meta[name="csrf"]').content
  const el = (tag, text, cls) => { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; if (cls) e.className = cls; return e }

  const panel = document.getElementById('ai-panel')
  if (panel) {
    document.getElementById('ai-button').addEventListener('click', async (ev) => {
      ev.target.disabled = true
      const status = el('p', undefined, 'progress')
      status.append(el('span', undefined, 'spinner'), el('span', 'Writing and checking the explanation. Up to 30 seconds.'))
      panel.append(status)
      try {
        const r = await fetch(`/api/explain/${panel.dataset.code}`, { method: 'POST', headers: { 'X-CSRF': csrf } })
        const d = await r.json()
        status.remove()
        render(d)
      } catch (e) {
        status.textContent = 'The explanation could not be loaded. The facts below are still complete.'
      }
    })
  }

  function render(d) {
    const box = el('div', undefined, 'ai-answer')
    document.getElementById('ai-button').hidden = true
    if (d.outcome !== 'answer') {
      box.append(el('p', `${d.message || 'The explanation is not available.'} The items on the left show every supplier's words and source.`, 'fallback'))
      panel.append(box); return
    }
    const a = d.answer
    box.append(el('span', 'Checked against the price lists', 'verified'))
    box.append(el('p', a.summary))
    for (const t of a.themes) {
      const s = el('div', undefined, 'answer-theme'); s.append(el('h3', t.theme)); s.append(el('p', t.explanation))
      const ul = el('ul')
      for (const id of t.fact_ids) {
        const it = a.items.find(x => x.fact_id === id)
        const li = el('li'); const link = el('a', id); link.href = `#${id}`; li.append(link)
        li.append(document.createTextNode(it ? (it.quote ? ` “${it.quote}” – ${it.comment}` : ` ${it.comment}`) : ' no reason recorded'))
        ul.append(li)
      }
      s.append(ul); box.append(s)
    }
    if (a.unexplained_fact_ids.length) box.append(el('p', `No reason recorded for ${a.unexplained_fact_ids.join(', ')}.`))
    if (a.warnings.length) { box.append(el('h3', 'Points to check')); const ul = el('ul'); a.warnings.forEach(w => ul.append(el('li', w))); box.append(ul) }
    box.append(el('p', `${d.model}, prompt ${d.prompt_version}. ${d.tokens_in} tokens in, ${d.tokens_out} out, USD ${d.cost_usd}, ${(d.latency_ms / 1000).toFixed(1)} s.`, 'meta'))
    panel.append(box)
  }

  document.querySelectorAll('button.pick').forEach(b => b.addEventListener('click', async () => {
    const r = await fetch('/api/pick-folder', { method: 'POST', headers: { 'X-CSRF': csrf } })
    const d = await r.json(); if (d.path) document.getElementById(b.dataset.target).value = d.path
  }))

  const test = document.getElementById('test-key')
  if (test) {
    test.addEventListener('click', async () => {
      const out = document.getElementById('test-result'); out.textContent = 'Testing…'
      const r = await fetch('/api/test-key', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRF': csrf },
        body: JSON.stringify({ api_key: document.getElementById('api_key').value, model: document.getElementById('model').value }) })
      const d = await r.json(); out.textContent = d.message
      document.getElementById('save').disabled = !d.ok
    })
  }
})()
