// Short, quiet synthesized robot murmurs; no audio files or network requests.
class IdleRobotSound {
  constructor() {
    this.context = null;
    this.enabled = true;
    this.idle = false;
    this.volume = .06;
    this.timer = null;
    this.source = null;
    this.gain = null;
    this.nextAt = 0;
    this.bursts = 0;
  }
  async unlock() {
    if (!this.enabled) return;
    this.context ||= new AudioContext();
    if (this.context.state === 'suspended') await this.context.resume();
    this.schedule();
  }
  setIdle(idle) {
    if (idle === this.idle) return;
    this.idle = idle;
    if (idle) this.schedule(); else this.stop();
  }
  setEnabled(enabled) {
    this.enabled = enabled;
    if (enabled) this.schedule(); else this.stop();
  }
  stop() {
    clearTimeout(this.timer);
    this.timer = null;
    this.nextAt = 0;
    if (this.gain && this.context) {
      const now = this.context.currentTime;
      this.gain.gain.cancelScheduledValues(now);
      this.gain.gain.setTargetAtTime(0, now, .008);
    }
    if (this.source) {
      try { this.source.stop(this.context.currentTime + .04); } catch {}
      this.source = null;
    }
  }
  schedule() {
    if (!this.enabled || !this.idle || this.timer || !this.context || this.context.state !== 'running') return;
    const delay = 5000 + Math.random() * 7000;
    this.nextAt = performance.now() + delay;
    this.timer = setTimeout(() => { this.timer = null; this.burst(); this.schedule(); }, delay);
  }
  burst() {
    if (!this.idle || !this.enabled || !this.context || this.context.state !== 'running') return;
    const ctx = this.context, seconds = .22 + Math.random() * .25;
    const buffer = ctx.createBuffer(1, Math.ceil(ctx.sampleRate * seconds), ctx.sampleRate);
    const samples = buffer.getChannelData(0), frequency = 90 + Math.random() * 60;
    for (let i = 0; i < samples.length; i++) {
      const t = i / ctx.sampleRate;
      const hum = Math.sin(2 * Math.PI * frequency * t + 2 * Math.sin(2 * Math.PI * 17 * t));
      const envelope = Math.min(1, t / .025, (seconds - t) / .06);
      samples[i] = envelope * (.22 * hum + .04 * (Math.random() * 2 - 1));
    }
    const source = ctx.createBufferSource(), filter = ctx.createBiquadFilter(), gain = ctx.createGain();
    source.buffer = buffer;
    filter.type = 'lowpass'; filter.frequency.value = 850;
    gain.gain.value = this.volume;
    source.connect(filter); filter.connect(gain); gain.connect(ctx.destination);
    this.source = source; this.gain = gain; this.bursts++;
    source.onended = () => { source.disconnect(); filter.disconnect(); gain.disconnect(); if (this.source === source) this.source = null; };
    source.start();
  }
  close() {
    this.idle = false;
    this.stop();
    if (this.context) this.context.close().catch(() => {});
    this.context = null;
  }
}
