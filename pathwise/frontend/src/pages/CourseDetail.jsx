import { useEffect, useRef, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import Layout from '../components/Layout'
import VideoPlayer from '../components/VideoPlayer'
import { DifficultyPill, ProgressBar } from '../components/ui'
import client from '../api/client'

const RESOURCE_ICON = { Video: '🎬', Reading: '📖', Practice: '🧩', Quiz: '📝', Example: '💡' }

export default function CourseDetail() {
  const { courseId } = useParams()
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const [course, setCourse] = useState(null)
  const [activeId, setActiveId] = useState(null)
  const [loading, setLoading] = useState(true)
  const [message, setMessage] = useState('')
  const secondsRef = useRef(0)

  const loadCourse = () =>
    client.get(`/api/courses/${courseId}`).then((res) => {
      setCourse(res.data)
      setActiveId((prev) => {
        if (prev) return prev
        const wanted = Number(searchParams.get('lesson'))
        const fromLink = res.data.lessons.find((l) => l.id === wanted)
        const firstIncomplete = res.data.lessons.find((l) => !l.completed) || res.data.lessons[0]
        return (fromLink || firstIncomplete)?.id
      })
    }).finally(() => setLoading(false))

  useEffect(() => { loadCourse() }, [courseId]) // eslint-disable-line react-hooks/exhaustive-deps

  const activeLesson = course?.lessons.find((l) => l.id === activeId) || null

  // Track time spent on the open lesson in 15s increments (only once enrolled)
  useEffect(() => {
    if (!activeLesson || !course?.enrolled) return
    client.post(`/api/lessons/${activeLesson.id}/open`)
    secondsRef.current = 0
    const interval = setInterval(() => {
      secondsRef.current += 15
      client.post(`/api/lessons/${activeLesson.id}/progress`, { time_spent_seconds: 15, completed: false })
    }, 15000)
    return () => clearInterval(interval)
  }, [activeId, course?.enrolled]) // eslint-disable-line react-hooks/exhaustive-deps

  const enroll = async () => {
    await client.post(`/api/courses/${courseId}/enroll`)
    setMessage('')
    loadCourse()
  }

  const markComplete = async () => {
    try {
      await client.post(`/api/lessons/${activeLesson.id}/progress`, { time_spent_seconds: 0, completed: true })
      loadCourse()
    } catch (e) {
      setMessage(e.response?.data?.detail || 'Could not mark this lesson complete.')
    }
  }

  // keep the sidebar + buttons in sync with live watch progress without refetching everything
  const onVideoStatus = (st) => {
    setCourse((prev) => prev && ({
      ...prev,
      lessons: prev.lessons.map((l) => l.id === st.lesson_id
        ? { ...l, video_completed: st.completed, video_watched_percent: st.watched_percent, quiz_unlocked: st.quiz_unlocked }
        : l),
    }))
  }

  if (loading) return <Layout><p className="text-navy-400">Loading course...</p></Layout>
  if (!course) return <Layout><p className="text-navy-400">Course not found.</p></Layout>

  const needsVideo = activeLesson?.has_video
  const videoDone = !needsVideo || activeLesson?.video_completed

  return (
    <Layout>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-navy-700">{course.title}</h1>
          <p className="text-sm text-navy-400 mt-1 max-w-2xl">{course.description}</p>
          <div className="mt-3 max-w-sm">
            <ProgressBar label="Course progress" percent={course.progress_percent} />
          </div>
        </div>
        {!course.enrolled && (
          <button onClick={enroll} className="btn-primary text-sm">Enroll to unlock videos &amp; quizzes</button>
        )}
      </div>

      <div className="grid md:grid-cols-3 gap-6">
        <div className="card md:col-span-1 h-fit">
          <h2 className="text-sm font-semibold text-navy-700 mb-3">Lessons</h2>
          <div className="space-y-1">
            {course.lessons.map((lesson) => (
              <button
                key={lesson.id}
                onClick={() => !lesson.locked && setActiveId(lesson.id)}
                disabled={lesson.locked}
                className={`w-full text-left px-3 py-2.5 rounded-xl text-sm flex items-center gap-2 transition-colors ${
                  activeId === lesson.id ? 'bg-navy-700 text-white' : lesson.locked ? 'text-navy-400 cursor-not-allowed' : 'hover:bg-navy-50 text-navy-700'
                }`}
              >
                <span>{lesson.locked ? '🔒' : lesson.completed ? '✅' : RESOURCE_ICON[lesson.resource_type] || '📄'}</span>
                <span className="flex-1">{lesson.title}</span>
                {course.enrolled && lesson.has_video && (
                  <span className={`text-[10px] px-1.5 py-0.5 rounded-full ${lesson.video_completed ? 'bg-teal-500/20 text-teal-600' : 'bg-white/20 opacity-80'}`}>
                    {lesson.video_completed ? 'watched' : `${Math.round(lesson.video_watched_percent)}%`}
                  </span>
                )}
              </button>
            ))}
          </div>
        </div>

        <div className="card md:col-span-2">
          {activeLesson ? (
            <div>
              <div className="flex items-center gap-2 mb-2">
                <DifficultyPill difficulty={activeLesson.difficulty} />
                <span className="pill bg-navy-50 text-navy-600">{activeLesson.resource_type}</span>
                <span className="pill bg-navy-50 text-navy-600">{activeLesson.estimated_minutes} min</span>
                {activeLesson.has_video && (
                  <span className="pill bg-navy-50 text-navy-600">🎬 {Math.max(1, Math.round(activeLesson.video_duration_seconds / 60))}+ min video</span>
                )}
              </div>
              <h2 className="text-lg font-semibold text-navy-700">{activeLesson.title}</h2>
              <p className="text-xs text-navy-400 mb-4">Topic: {activeLesson.topic}</p>

              {activeLesson.has_video && (
                course.enrolled && activeLesson.video_url ? (
                  <VideoPlayer
                    key={activeLesson.id}
                    lessonId={activeLesson.id}
                    url={activeLesson.video_url}
                    initialStatus={{ watched_percent: activeLesson.video_watched_percent, completed: activeLesson.video_completed }}
                    onStatus={onVideoStatus}
                  />
                ) : (
                  <div className="rounded-xl bg-navy-50/70 aspect-video flex flex-col items-center justify-center gap-3 mb-5 text-center px-6">
                    <span className="text-4xl">🔒</span>
                    <p className="text-sm text-navy-600">Enroll in this course to watch the lesson video and unlock its quiz.</p>
                    <button onClick={enroll} className="btn-primary text-sm">Enroll now</button>
                  </div>
                )
              )}

              <div className="bg-navy-50/60 rounded-xl p-6 text-navy-700 text-sm leading-relaxed mb-6">
                {activeLesson.content_notes}
              </div>

              <div className="flex flex-wrap items-center gap-3">
                <button
                  onClick={() => navigate(`/assessments/${activeLesson.quiz_id}`)}
                  disabled={!course.enrolled || !activeLesson.quiz_id || !activeLesson.quiz_unlocked}
                  className="btn-primary text-sm disabled:opacity-40 disabled:cursor-not-allowed"
                >
                  {activeLesson.quiz_unlocked ? '📝 Take the quiz' : '🔒 Quiz locked'}
                </button>
                <button
                  onClick={markComplete}
                  disabled={activeLesson.completed || !course.enrolled || !videoDone}
                  className="btn-teal text-sm disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  {activeLesson.completed ? 'Completed' : 'Mark as Complete'}
                </button>
                {course.enrolled && !videoDone && (
                  <span className="text-xs text-navy-400">Finish the video to unlock the quiz and completion.</span>
                )}
              </div>
              {message && <p className="text-xs text-highlight-600 mt-3">{message}</p>}
            </div>
          ) : (
            <p className="text-navy-400">Select a lesson to begin.</p>
          )}
        </div>
      </div>
    </Layout>
  )
}
