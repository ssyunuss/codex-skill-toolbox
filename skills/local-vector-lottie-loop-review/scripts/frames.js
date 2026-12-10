// Evaluated in the isolated local Chromium target after loading the pinned SVG player.
async function reviewFrames(document, maxEdge) {
  const width = Math.max(1, Math.round(document.w * Math.min(1, maxEdge / Math.max(document.w, document.h))));
  const height = Math.max(1, Math.round(document.h * Math.min(1, maxEdge / Math.max(document.w, document.h))));
  const host = window.document.body.appendChild(window.document.createElement('div'));
  host.style.cssText = 'width:' + width + 'px;height:' + height + 'px';
  const anim = lottie.loadAnimation({container: host, renderer: 'svg', loop: false, autoplay: false, animationData: document});
  anim.setSubframe(false);
  if (!anim.isLoaded) await new Promise((resolve, reject) => {
    anim.addEventListener('DOMLoaded', resolve);
    anim.addEventListener('data_failed', () => reject(Error('The player could not load the document.')));
  });
  const total = anim.totalFrames;
  if (!Number.isInteger(total) || total < 1) throw Error('No displayable frame.');
  const canvas = window.document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d', {willReadFrequently: true});
  const samples = [0, Math.floor(total / 2), total - 1];
  const sheet = window.document.createElement('canvas');
  sheet.width = (width + 12) * 3 + 12;
  sheet.height = height + 40;
  const tiles = sheet.getContext('2d');
  tiles.fillStyle = '#eceeea';
  tiles.fillRect(0, 0, sheet.width, sheet.height);
  tiles.font = '14px sans-serif';
  const images = {}, serializer = new XMLSerializer();
  let first, prior, hasVisiblePixels = false;
  const steps = [];

  // Use premultiplied RGB plus alpha. Fully transparent RGB carries no visible difference.
  function difference(a, b) {
    let sum = 0, changed = 0;
    for (let p = 0; p < a.length; p += 4) {
      const alphaA = a[p+3] / 255, alphaB = b[p+3] / 255;
      let delta = Math.abs(a[p+3] - b[p+3]);
      for (let c = 0; c < 3; c++) delta += Math.abs(a[p+c]*alphaA - b[p+c]*alphaB);
      if (delta > 0) changed++;
      sum += delta;
    }
    return {meanAbsoluteDelta:sum / (a.length * 255), changedPixels:changed};
  }

  let maxStep = null, lastStep = null;
  for (let n = 0; n < total; n++) {
    anim.goToAndStop(n, true);
    if (anim.currentFrame !== n) throw Error('Player did not seek to frame ' + n);
    const svg = host.querySelector('svg').cloneNode(true);
    svg.setAttribute('width', width);
    svg.setAttribute('height', height);
    svg.style.width = width + 'px';
    svg.style.height = height + 'px';
    const url = URL.createObjectURL(new Blob([serializer.serializeToString(svg)], {type:'image/svg+xml'}));
    try {
      const img = new Image();
      img.src = url;
      await img.decode();
      ctx.clearRect(0, 0, width, height);
      ctx.drawImage(img, 0, 0, width, height);
    } finally { URL.revokeObjectURL(url); }
    const pixels = ctx.getImageData(0, 0, width, height).data;
    if (!hasVisiblePixels) {
      for (let i = 3; i < pixels.length; i += 4) if (pixels[i]) { hasVisiblePixels = true; break; }
    }
    if (n === 0) first = pixels;
    else {
      lastStep = {from:n-1, to:n, ...difference(prior, pixels)};
      steps.push(lastStep.meanAbsoluteDelta);
      if (!maxStep || lastStep.meanAbsoluteDelta > maxStep.meanAbsoluteDelta) maxStep = lastStep;
    }
    prior = pixels;
    for (let i = 0; i < samples.length; i++) {
      if (samples[i] !== n) continue;
      images[['first.png','middle.png','last.png'][i]] = canvas.toDataURL('image/png').split(',')[1];
      const left = 12 + i*(width+12);
      tiles.fillStyle = '#253436';
      tiles.fillText('Kare ' + n, left, 20);
      tiles.drawImage(canvas, left, 30);
    }
  }
  const seam = {from:total-1, to:0, ...difference(prior, first)};
  const sorted = steps.slice().sort((a,b) => a-b);
  const mid = Math.floor(sorted.length / 2);
  const median = sorted.length ? (sorted[mid] + sorted[Math.floor((sorted.length-1)/2)]) / 2 : null;
  let observation;
  if (!hasVisiblePixels) observation = 'NO_VISIBLE_CONTENT';
  else if (total === 1) observation = 'SINGLE_FRAME';
  else if (maxStep.changedPixels === 0 && seam.changedPixels === 0) observation = 'NO_VISIBLE_CHANGE';
  else if (seam.meanAbsoluteDelta > maxStep.meanAbsoluteDelta) observation = 'WRAP_ABOVE_LARGEST_INTERNAL_CHANGE';
  else observation = 'WRAP_WITHIN_INTERNAL_RANGE';
  images['frames.png'] = sheet.toDataURL('image/png').split(',')[1];
  const result = {player:lottie.version, renderer:'lottie-web SVG rasterized by Chromium',
    inputSize:[document.w,document.h], rasterSize:[width,height], frameRate:anim.frameRate,
    firstCompositionFrame:anim.firstFrame, framesRendered:total, samples, observation,
    hasVisiblePixels, wrap:seam, internal:{pairs:steps.length, medianMeanAbsoluteDelta:median,
      largest:maxStep,last:lastStep}, intent:'NOT_ASSESSED'};
  anim.destroy();
  return {result, images};
}
