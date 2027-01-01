'use strict';
const origin = 'https://englishladder.com';
const frame = document.querySelector('iframe');
const fields = document.querySelector('.controls');
const code = document.querySelector('#code');
const url = document.querySelector('#url');
const statusLine = document.querySelector('#status');

function configure() {
  const value = id => document.getElementById(id).value.toLowerCase();
  const options = new URLSearchParams({level: value('level'), theme: value('theme')});
  const preview = new URL('../embed/?' + options, location.href);
  if (frame.src !== preview.href) frame.src = preview.href;
  frame.width = value('width');
  frame.height = value('height');
  url.value = origin + preview.pathname + preview.search;
  url.hidden = true;
  code.value = `<iframe src="${url.value.replaceAll('&', '&amp;')}" title="English Ladder daily lesson" width="${frame.width}" height="${frame.height}" style="border:0;max-width:100%" loading="lazy"></iframe>`;
  statusLine.textContent = '';
}

async function copy(field, status, label) {
  try {
    await navigator.clipboard.writeText(field.value);
    status.textContent = label + ' copied.';
  } catch {
    field.hidden = false;
    field.select();
    status.textContent = 'Select Copy to copy the highlighted text.';
  }
}

fields.addEventListener('change', configure);
fields.querySelector('[data-copy="code"]').onclick = () => copy(code, statusLine, 'Code');
fields.querySelector('[data-copy="url"]').onclick = () => copy(url, statusLine, 'Link');
configure();

for (const link of document.querySelectorAll('li a')) {
  const status = document.createElement('span');
  status.setAttribute('role', 'status');
  const button = document.createElement('button');
  button.textContent = 'Copy link';
  button.setAttribute('aria-label', 'Copy link for ' + link.textContent);
  const field = document.createElement('input');
  field.hidden = field.readOnly = true;
  field.setAttribute('aria-label', link.textContent + ' URL');
  field.value = origin + new URL(link.href).pathname;
  button.onclick = () => copy(field, status, 'Link');
  link.after(status, button, field);
}
