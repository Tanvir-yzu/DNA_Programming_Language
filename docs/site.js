const byId = id => document.getElementById(id);

// Keep source text intact for selection and clipboard use.
function highlight(el, text) {
  const tokens = /("[^"\n]*"|\b(?:def|return|fn|let|int)\b|\b(?:sum_to|main|print|println|heap|move|set|get)\b|\b\d+\b)/g;
  el.replaceChildren(...text.split(tokens).map((part, i) => {
    if (i % 2 === 0) return part;
    const tag = part.startsWith('"') ? 'i' : /^\d/.test(part) ? 'span' :
      /^(def|return|fn|let|int)$/.test(part) ? 'em' : 'strong';
    const node = document.createElement(tag);
    if (tag === 'span') node.className = 'num';
    node.textContent = part;
    return node;
  }));
}

function choices(id, update) {
  const buttons = [...byId(id).querySelectorAll('button')];
  buttons.forEach((button, index) => button.addEventListener('click', () => {
    buttons.forEach(b => b.setAttribute('aria-pressed', String(b === button)));
    update(index);
  }));
  update(0);
}

const sum = byId('source').textContent;
const descriptions = [
  byId('description').textContent,
  'Assign a value and DNA infers its type. For a short script the compiler supplies the entry point.',
  'Prefer braces? Declare immutable integers with let and print the result using a single placeholder.',
  'Save this as hello.dna and run dna serve hello.dna. Open 127.0.0.1:8000 locally to see the response.'
];
let selected = 0;
function example() {
  const n = Number(byId('n').value);
  const examples = [
    [sum.replace('100', n), n * (n + 1) / 2],
    ['a = 10\nb = 20\nc = a + b\nprint("total"{c})', 'total 30'],
    ['fn main() {\n    let a = 10;\n    let b = 20;\n    let c = a + b;\n    println!("{}", c);\n}', '30'],
    ['# GET / text/plain\ndef main() -> int:\n    print("Hello, DNA!")\n    return 0', 'Hello, DNA!']
  ];
  byId('value').textContent = n;
  byId('n').hidden = byId('value').parentElement.hidden = selected !== 0;
  byId('answer').value = examples[selected][1];
  highlight(byId('source'), examples[selected][0]);
}
byId('n').addEventListener('input', example);
choices('samples', i => {
  selected = i;
  byId('description').textContent = descriptions[i];
  example();
});

const owner = byId('owner').textContent;
choices('memory', i => {
  highlight(byId('owner'), i ? owner.replace('get(owned', 'get(data') : owner);
  const verdict = byId('verdict');
  verdict.classList.toggle('error', Boolean(i));
  verdict.innerHTML = i ? '<b>Compile error</b> Line 5 &middot; use after move' : 'Output <b>42</b>';
});

const commands = byId('commands').textContent;
choices('platform', i => {
  byId('commands').textContent = i ? commands.replaceAll('python ', 'python3 ') : commands;
});

for (const button of document.querySelectorAll('.copy')) {
  const original = button.innerHTML;
  let timer;
  button.addEventListener('click', async () => {
    const target = byId(button.dataset.for);
    try {
      await navigator.clipboard.writeText(target.textContent);
      button.textContent = 'Copied!';
    } catch {
      const range = document.createRange();
      range.selectNodeContents(target);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      button.textContent = 'Selected';
    }
    clearTimeout(timer);
    timer = setTimeout(() => { button.innerHTML = original; }, 1700);
  });
}
