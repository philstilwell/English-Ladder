'use strict';
const options = new URLSearchParams(location.search);
const theme = options.get('theme');
document.documentElement.dataset.theme = ['dark', 'auto'].includes(theme) ? theme : 'light';
const links = [...document.querySelectorAll('nav a')];
const level = link => link.textContent.toLowerCase();
const selected = links.find(link => level(link) === options.get('level'));
if (selected) {
  for (const link of links) link.hidden = link !== selected;
}

async function showLesson() {
  const response = await fetch('../feed.json');
  if (!response.ok) throw new Error('Daily feed unavailable');
  const {items} = await response.json();
  const day = items[0]._edition;
  if (!/^\d{4}-\d\d-\d\d$/.test(day)) throw new Error('Invalid lesson date');
  const story = items.find(item => item._edition === day && item.tags.includes(level(selected || links[0])));
  if (!story) return;
  const date = document.querySelector('time');
  date.dateTime = day;
  date.textContent = new Date(day).toLocaleDateString('en-US', {
    month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC'
  });
  document.querySelector('h1').textContent = story.title;
  document.querySelector('#overview').textContent = story.content_text;
  for (const link of links) link.href = `../news/${day}/${level(link)}.html`;
  if (story.image) {
    const art = document.querySelector('#art');
    art.onload = () => { art.hidden = false; };
    art.src = new URL(story.image).pathname;
  }
}

// Keep the static, rolling level links usable during a failed feed request.
showLesson().catch(() => {});
