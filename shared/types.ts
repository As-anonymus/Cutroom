// Timeline document. Times are seconds; positions are fractions of the frame.
export type TrackType = 'text' | 'subtitle' | 'image' | 'overlay' | 'transition' | 'video' | 'voice' | 'sfx' | 'music'
export const AUDIO_TRACKS: TrackType[] = ['voice', 'sfx', 'music']
export interface Word { w: string; s: number; e: number }
export interface Key { t: number; v: number }
export interface Color { brightness: number; contrast: number; saturation: number; temperature: number; vignette: number; grain: number }
export interface TextStyle {
  font: string; size: number; weight: number; color: string; highlight: string
  outline: string; outlineWidth: number; shadow: number; shadowColor: string
  bg: string; bgOpacity: number; bgRadius: number; align: 'left' | 'center' | 'right'
  uppercase: boolean; letterSpacing: number; lineHeight: number; maxWidth: number
}
export type Motion = 'none' | 'zoom-in' | 'zoom-out' | 'pan-left' | 'pan-right' | 'pan-up' | 'pan-down' | 'drift' | 'punch-in' | 'shake'
export type TextAnim = 'none' | 'fade' | 'pop' | 'slide-up' | 'slide-left' | 'typewriter' | 'blur-in' | 'words' | 'bounce'
export type CaptionMode = 'plain' | 'karaoke' | 'box' | 'pop' | 'reveal'
export type TransitionKind = 'crossfade' | 'dip-black' | 'dip-white' | 'wipe-left' | 'wipe-up' | 'slide-left' | 'slide-up' | 'zoom' | 'whip' | 'blur' | 'glitch' | 'iris'
export interface Clip {
  id: string; assetId?: string; name?: string; start: number; duration: number
  in?: number; speed?: number; sceneId?: string
  // visual
  x?: number; y?: number; scale?: number; rotation?: number; opacity?: number; fit?: 'cover' | 'contain'
  crop?: { l: number; t: number; r: number; b: number }; flip?: boolean
  motion?: Motion; motionAmount?: number; color?: Partial<Color>; blur?: number; bgBlur?: boolean
  fadeIn?: number; fadeOut?: number; opacityKeys?: Key[]
  // text, captions and graphics
  kind?: 'text' | 'progress' | 'box' | 'counter'; text?: string; style?: Partial<TextStyle>; anim?: TextAnim; animOut?: TextAnim
  words?: Word[]; captionMode?: CaptionMode; from?: number; to?: number; w?: number; h?: number
  // transition track
  transition?: TransitionKind
  // audio
  volume?: number; volumeKeys?: Key[]; duck?: number; denoise?: boolean; muted?: boolean
}
export interface Track { id: string; type: TrackType; name: string; locked?: boolean; hidden?: boolean; muted?: boolean; solo?: boolean; volume?: number; clips: Clip[] }
export interface Marker { id: string; t: number; label?: string }
export interface Timeline { version: 1; width: number; height: number; fps: number; background?: string; tracks: Track[]; markers?: Marker[] }

export const DEFAULT_STYLE: TextStyle = {
  font: 'Inter', size: 0.05, weight: 700, color: '#ffffff', highlight: '#ffd23f', outline: '#000000', outlineWidth: 0,
  shadow: 0.35, shadowColor: '#000000', bg: '#000000', bgOpacity: 0, bgRadius: 0.25, align: 'center', uppercase: false,
  letterSpacing: 0, lineHeight: 1.15, maxWidth: 0.84,
}
export const DEFAULT_COLOR: Color = { brightness: 1, contrast: 1, saturation: 1, temperature: 0, vignette: 0, grain: 0 }
export const clipEnd = (c: Clip) => c.start + c.duration
export const timelineEnd = (tl: Timeline) => Math.max(0, ...tl.tracks.flatMap(t => t.clips.map(clipEnd)))
export const sourceTime = (c: Clip, t: number) => (c.in ?? 0) + Math.max(0, t - c.start) * (c.speed ?? 1)
export function keyed(keys: Key[] | undefined, t: number, dflt = 1): number {
  if (!keys?.length) return dflt
  const k = [...keys].sort((a, b) => a.t - b.t)
  if (t <= k[0].t) return k[0].v
  for (let i = 1; i < k.length; i++) if (t <= k[i].t) return k[i - 1].v + (k[i].v - k[i - 1].v) * (t - k[i - 1].t) / Math.max(1e-6, k[i].t - k[i - 1].t)
  return k[k.length - 1].v
}
