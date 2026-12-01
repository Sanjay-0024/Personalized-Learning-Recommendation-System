import { useEffect, useRef, useState } from 'react'
import client from '../api/client'

/**
 * Lesson video player that reports REAL watch time to the backend.
 *
 * - Plays a local file (/videos/x.mp4), any http(s) .mp4/.webm, or a YouTube link.
 * - While the video is playing it sends a heartbeat every 5 s with the playback
 *   position. The server credits watch time from the position advancing but never
 *   faster than real time, so dragging the slider to the end does NOT unlock the quiz.
 * - Calls onStatus(status) after every heartbeat; status.completed turns true once
 *   the required share of the video (90% by default) has been watched.
 */
const BEAT_MS = 5000

function youtubeId(url) {
  const m = url.match(/(?:youtu\.be\/|youtube\.com\/(?:watch\?v=|embed\/|shorts\/))([\w-]{11})/)
  return m ? m[1] : null
}

let ytReady
function loadYouTubeApi() {
  if (window.YT?.Player) return Promise.resolve(window.YT)
  if (!ytReady) {
    ytReady = new Promise((resolve) => {
      const prev = window.onYouTubeIframeAPIReady
      window.onYouTubeIframeAPIReady = () => { prev?.(); resolve(window.YT) }
      const s = document.createElement('script')
      s.src = 'https://www.youtube.com/iframe_api'
      document.body.appendChild(s)
    })
  }
  return ytReady
}

export default function VideoPlayer({ lessonId, url, initialStatus, onStatus }) {
  const [status, setStatus] = useState(initialStatus || { watched_percent: 0, completed: false })
  const [error, setError] = useState('')
  const videoRef = useRef(null)
  const ytBoxRef = useRef(null)
  const ytPlayer = useRef(null)
  const timer = useRef(null)
  const probe = useRef({ time: () => 0, duration: () => 0 })
  const ytId = youtubeId(url)

  const beat = async () => {
    try {
      const { data } = await client.post(`/api/lessons/${lessonId}/video/heartbeat`, {
        position_seconds: probe.current.time() || 0,
        duration_seconds: probe.current.duration() || 0,
      })
      setStatus(data)
      onStatus?.(data)
    } catch (e) {
      setError(e.response?.data?.detail || 'Could not save your video progress.')
    }
  }
  const startBeats = () => { if (!timer.current) timer.current = setInterval(beat, BEAT_MS) }
  const stopBeats = () => { clearInterval(timer.current); timer.current = null; beat() }

  useEffect(() => {
    if (ytId) {
      let cancelled = false
      loadYouTubeApi().then((YT) => {
        if (cancelled || !ytBoxRef.current) return
        ytPlayer.current = new YT.Player(ytBoxRef.current, {
          videoId: ytId,
          playerVars: { rel: 0, modestbranding: 1, playsinline: 1 },
          events: {
            onReady: () => {
              probe.current = {
                time: () => ytPlayer.current?.getCurrentTime?.() || 0,
                duration: () => ytPlayer.current?.getDuration?.() || 0,
              }
            },
            onStateChange: (e) => {
              if (e.data === 1) startBeats()                 // playing
              else if (e.data === 2 || e.data === 0) stopBeats() // paused / ended
            },
          },
        })
      })
      return () => {
        cancelled = true
        clearInterval(timer.current); timer.current = null
        try { ytPlayer.current?.destroy() } catch (e) { /* ignore */ }
      }
    }
    const v = videoRef.current
    probe.current = { time: () => v?.currentTime || 0, duration: () => v?.duration || 0 }
    return () => { clearInterval(timer.current); timer.current = null }
  }, [lessonId, url]) // eslint-disable-line react-hooks/exhaustive-deps

  const pct = Math.round(status.watched_percent || 0)
  return (
    <div className="mb-5">
      <div className="rounded-xl overflow-hidden bg-black aspect-video">
        {ytId ? (
          <div ref={ytBoxRef} className="w-full h-full" />
        ) : (
          <video
            ref={videoRef}
            src={url}
            controls
            playsInline
            controlsList="nodownload"
            className="w-full h-full"
            onPlay={startBeats}
            onPause={stopBeats}
            onEnded={stopBeats}
          />
        )}
      </div>

      <div className="mt-3">
        <div className="flex justify-between text-xs mb-1.5">
          <span className={status.completed ? 'text-teal-600 font-semibold' : 'text-navy-500'}>
            {status.completed
              ? '✅ Video watched - the quiz for this lesson is unlocked'
              : `Watched ${pct}% of the required viewing - watch the video to unlock the quiz`}
          </span>
          <span className="text-navy-400">{status.completed ? 100 : pct}%</span>
        </div>
        <div className="h-2 w-full bg-navy-50 rounded-full overflow-hidden">
          <div
            className={`h-full rounded-full transition-all ${status.completed ? 'bg-teal-500' : 'bg-highlight-500'}`}
            style={{ width: `${status.completed ? 100 : pct}%` }}
          />
        </div>
        {error && <p className="text-xs text-highlight-600 mt-2">{error}</p>}
      </div>
    </div>
  )
}
