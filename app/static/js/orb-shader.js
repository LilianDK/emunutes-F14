// Zeichnung des Ensō auf der Grafikkarte (GLSL): ein Kreis aus einem einzigen Pinselstrich, in dem lila und hellblaue
// Tinte fließt. Die Farben kommen aus css/theme.css, Größe, Atem und Zeit aus orb.js.

export const VERTEX = "attribute vec2 a; void main() { gl_Position = vec4(a, 0., 1.); }";

export const FRAGMENT = `
precision highp float;
uniform vec2 center;      // Mitte in Pixeln
uniform float radius;     // in Pixeln
uniform float breath;     // 0 ausgeatmet, 1 eingeatmet
uniform float stroke;     // 0 bis 1: wie weit der Pinsel schon gezogen ist
uniform float voice, dim, time;
uniform vec3 hot, mid;                        // Schein
uniform vec3 inkBlue, inkViolet, inkDeep;     // Tinte

const float TAU = 6.2832;
const float START = 3.75;     // Ansatz unten links, von dort im Uhrzeigersinn
const float SWEEP = 6.02;     // knapp vor dem vollen Kreis: das Ende bleibt offen

float hash(vec3 p) { p = fract(p * .3183099 + .1); p *= 17.; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float noise(vec3 x) {
  vec3 i = floor(x), f = fract(x);
  f = f * f * (3. - 2. * f);
  return mix(mix(mix(hash(i), hash(i + vec3(1, 0, 0)), f.x), mix(hash(i + vec3(0, 1, 0)), hash(i + vec3(1, 1, 0)), f.x), f.y),
             mix(mix(hash(i + vec3(0, 0, 1)), hash(i + vec3(1, 0, 1)), f.x), mix(hash(i + vec3(0, 1, 1)), hash(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}
float cloud(vec3 p) { return .55 * noise(p) + .28 * noise(p * 2.1 + 3.1) + .14 * noise(p * 4.3 + 7.7); }

// Strichmitte und halbe Breite an der Stelle s (0 = Ansatz, 1 = Ende)
float middle(float s) { return .80 + .035 * sin(s * TAU + .6) + .018 * sin(s * 11.) - .05 * smoothstep(.75, 1., s); }
float halfWidth(float s) { return .150 + .040 * sin(s * 5.2 + .4) + .012 * sin(s * 17.) + .03 * exp(-s * s * 500.) - .035 * smoothstep(.6, 1., s); }

// Deckkraft der Tinte: satt am Ansatz, gegen Ende und am äußeren Rand trocken mit Borstenspuren
float brush(float s, float t, float r, float pixel) {
  float w = halfWidth(s);
  float ragged = (noise(vec3(s * 38., t * 1.5, 3.)) - .5) * .16 + (noise(vec3(s * 130., t * 4., 9.)) - .5) * .09;
  float edge = (1. - abs(t + ragged)) * w;
  float body = smoothstep(-pixel, pixel, edge);
  float hair = .62 * noise(vec3(t * 17. + 40., s * 5., 1.)) + .38 * noise(vec3(t * 46. + 90., s * 13., 5.));
  float dry = .62 * smoothstep(.40, 1.04, s) + .42 * smoothstep(.25, 1., t) * smoothstep(.04, .22, s) + .16 * smoothstep(-.6, -1., t) - .12;
  float wet = smoothstep(dry - .07, dry + .09, hair + .12);
  // Ansatz: der Pinsel setzt schräg auf; Ende: jede Borste hebt woanders ab
  float head = smoothstep(-.004, .008, s - .010 * (1. + t) - .030 * t * t - .010 * noise(vec3(t * 4., 2., 2.)));
  float reach = min(stroke * 1.12, 1.02) - .09 * hash(vec3(floor(t * 26.), 1., 4.)) * smoothstep(0., .2, stroke) - .02;
  float tail = 1. - smoothstep(reach - .03, reach + .004, s);
  return body * wet * head * tail;
}

void main() {
  vec2 p = (gl_FragCoord.xy - center) / radius;
  p.y *= 1.03;                                                  // von Hand gezogen ist kein Kreis exakt rund
  float r = length(p);
  float s = mod(START - atan(p.y, p.x), TAU) / SWEEP;
  float t = (r - middle(s)) / halfWidth(s);                     // -1 innen, 1 außen

  // Schein um den Strich: weitet sich beim Einatmen; ganz außen auf null, damit kein Rand entsteht
  float away = abs(r - .80);
  float halo = exp(-max(away - .08, 0.) * (4.6 - 1.5 * breath)) * smoothstep(2.6, .9, r) * (.24 + .26 * breath + .18 * voice) * dim * stroke;
  vec3 glow = mix(mid, hot, .5 + .5 * clamp(p.y - p.x, -1., 1.));
  vec4 result = vec4(glow * halo, halo);                        // Farbe mit Deckkraft multipliziert

  if (abs(t) < 1.3 && s < 1.02) {
    float cover = brush(s, t, r, 1.2 / radius);
    // Farbe: Wolken, die langsam im Strich weiterziehen
    vec3 q = vec3(p * 1.7, time * .05);
    vec2 warp = vec2(cloud(q), cloud(q + vec3(5.2, 1.3, 2.8))) - .5;
    float f = cloud(vec3(p * 1.9 + 2.6 * warp, 4. - time * .04));
    vec3 col = mix(inkBlue, inkViolet, smoothstep(.36, .60, f + .22 * warp.x));
    col = mix(col, inkDeep, smoothstep(.04, .26, warp.y) * .65);
    float vein = pow(.5 + .5 * sin(f * 40. + warp.x * 8.), 3.);
    col = mix(col, vec3(.93, .92, 1.), vein * .30 + .42 * smoothstep(.54, .70, cloud(q * 1.3 + vec3(warp * 2., 9.))));
    // Milchig von innen beleuchtet, feine Borstenlinien, hellerer Rand wie bei eingetrockneter Tinte
    col = mix(col, vec3(1.), .10 + .10 * breath + .10 * voice);
    col *= .90 + .20 * noise(vec3(t * 24., s * 9., 7.));
    col += .14 * smoothstep(.72, .98, abs(t));
    result = mix(result, vec4(clamp(col, 0., 1.), 1.), cover * .96 * mix(.45, 1., dim));
  }
  result.rgb += (hash(vec3(gl_FragCoord.xy, 1.)) - .5) * .012 * result.a;    // feines Korn gegen Farbstufen
  gl_FragColor = result;
}`;
