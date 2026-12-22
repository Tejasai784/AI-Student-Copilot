import React, { useMemo, useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import * as Dialog from '@radix-ui/react-dialog';
import {
  AlertTriangle,
  Calendar as CalendarIcon,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  Clock,
  Download,
  Edit2,
  MapPin,
  Plus,
  RefreshCw,
  Trash2,
  Upload,
  User as UserIcon,
  X,
} from 'lucide-react';
import { api } from '../../lib/api';
import { useGsapReveal } from '../../hooks/useGsapReveal';
import {
  CalendarEventItem,
  CalendarEventType,
  TimetableSlotItem,
  TimetableSlotType,
} from '../../types';
import { PageHeader } from '../ui/Primitives';
import { Badge } from '../ui/badge';
import { Button } from '../ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '../ui/card';
import { Input } from '../ui/input';
import { Separator } from '../ui/separator';
import { Skeleton } from '../ui/skeleton';

const WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'] as const;
const EVENT_TYPES: CalendarEventType[] = ['CLASSWORK', 'EXAM', 'HOLIDAY', 'LAB', 'DEADLINE', 'EVENT'];
const SLOT_TYPES: TimetableSlotType[] = ['LECTURE', 'LAB', 'TUTORIAL', 'BREAK'];

const EVENT_BADGE_VARIANT: Record<CalendarEventType, 'default' | 'destructive' | 'success' | 'orange' | 'warning' | 'secondary' | 'outline'> = {
  EXAM: 'destructive',
  DEADLINE: 'warning',
  HOLIDAY: 'success',
  CLASSWORK: 'orange',
  LAB: 'outline',
  EVENT: 'secondary',
};

const EVENT_DOT_CLASS: Record<CalendarEventType, string> = {
  EXAM: 'bg-weak',
  DEADLINE: 'bg-amber-400',
  HOLIDAY: 'bg-good',
  CLASSWORK: 'bg-orange-500',
  LAB: 'bg-indigo-500',
  EVENT: 'bg-ink-muted',
};

const SLOT_BADGE_VARIANT: Record<TimetableSlotType, 'default' | 'outline' | 'warning' | 'secondary'> = {
  LECTURE: 'default',
  LAB: 'outline',
  TUTORIAL: 'warning',
  BREAK: 'secondary',
};

const SAMPLE_CSV = [
  'day_of_week,period_number,start_time,end_time,subject_name,subject_code,faculty,room,slot_type,section,semester',
  'Monday,1,09:00,09:50,Database Management Systems,CS301,Dr. Faculty Name,A-204,LECTURE,CSE-A,Current Semester',
  'Monday,2,09:50,10:40,Computer Networks,CS302,Prof. Faculty Name,A-204,LECTURE,CSE-A,Current Semester',
  'Monday,3,10:50,12:30,DBMS Lab,CS301L,Dr. Faculty Name,Lab-2,LAB,CSE-A,Current Semester',
  'Tuesday,1,09:00,09:50,Operating Systems,CS303,Prof. Faculty Name,A-204,LECTURE,CSE-A,Current Semester',
].join('\n');

function toIsoDate(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(
    d.getDate()
  ).padStart(2, '0')}`;
}

function getTodayWeekday(): string {
  const day = new Date().toLocaleDateString('en-US', { weekday: 'long' });
  return WEEKDAYS.includes(day as (typeof WEEKDAYS)[number]) ? day : 'Monday';
}

function getCurrentHHMM(): string {
  const now = new Date();
  return `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`;
}

function daysUntil(isoDate: string): number {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const [y, m, d] = isoDate.split('-').map(Number);
  const target = new Date(y, (m || 1) - 1, d || 1);
  return Math.round((target.getTime() - today.getTime()) / (1000 * 60 * 60 * 24));
}

function formatReadableDate(iso: string): string {
  const [y, m, d] = iso.split('-').map(Number);
  return new Date(y, (m || 1) - 1, d || 1).toLocaleDateString('en-IN', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });
}

export const CalendarView: React.FC = () => {
  const rootRef = useRef<HTMLDivElement>(null);
  const queryClient = useQueryClient();

  const [activeTab, setActiveTab] = useState<'calendar' | 'timetable'>('calendar');
  const [monthCursor, setMonthCursor] = useState(() => {
    const n = new Date();
    return new Date(n.getFullYear(), n.getMonth(), 1);
  });
  const [selectedDayIso, setSelectedDayIso] = useState<string>(() => toIsoDate(new Date()));
  const [eventFilter, setEventFilter] = useState<'ALL' | CalendarEventType>('ALL');
  const [semesterFilter, setSemesterFilter] = useState<string>('ALL');

  // Timetable filters
  const [timetableView, setTimetableView] = useState<'daily' | 'weekly'>('daily');
  const [activeDay, setActiveDay] = useState<string>(() => getTodayWeekday());
  const [selectedSection, setSelectedSection] = useState<string>('ALL');

  // Event modal state
  const [eventModalOpen, setEventModalOpen] = useState(false);
  const [editingEvent, setEditingEvent] = useState<CalendarEventItem | null>(null);
  const [evSemester, setEvSemester] = useState('Current Semester');
  const [evTitle, setEvTitle] = useState('');
  const [evType, setEvType] = useState<CalendarEventType>('EXAM');
  const [evStart, setEvStart] = useState(() => toIsoDate(new Date()));
  const [evEnd, setEvEnd] = useState(() => toIsoDate(new Date()));
  const [evNotes, setEvNotes] = useState('');
  const [evError, setEvError] = useState<string | null>(null);
  const [evSaving, setEvSaving] = useState(false);

  // Timetable slot modal state
  const [slotModalOpen, setSlotModalOpen] = useState(false);
  const [editingSlot, setEditingSlot] = useState<TimetableSlotItem | null>(null);
  const [slSemester, setSlSemester] = useState('Current Semester');
  const [slSection, setSlSection] = useState('CSE-A');
  const [slDay, setSlDay] = useState<string>(() => getTodayWeekday());
  const [slPeriod, setSlPeriod] = useState('1');
  const [slStart, setSlStart] = useState('09:00');
  const [slEnd, setSlEnd] = useState('09:50');
  const [slSubject, setSlSubject] = useState('');
  const [slCode, setSlCode] = useState('');
  const [slFaculty, setSlFaculty] = useState('');
  const [slRoom, setSlRoom] = useState('');
  const [slType, setSlType] = useState<TimetableSlotType>('LECTURE');
  const [slError, setSlError] = useState<string | null>(null);
  const [slSaving, setSlSaving] = useState(false);

  // File / Image import modal state (works for both Calendar & Timetable)
  const [uploadModalOpen, setUploadModalOpen] = useState(false);
  const [uploadTarget, setUploadTarget] = useState<'calendar' | 'timetable'>('calendar');
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadSemester, setUploadSemester] = useState('Current Semester');
  const [uploadSection, setUploadSection] = useState('CSE-A');
  const [uploadReplace, setUploadReplace] = useState(false);
  const [uploadFeedback, setUploadFeedback] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);

  // Export notice
  const [notice, setNotice] = useState<string | null>(null);

  const eventsQuery = useQuery({
    queryKey: ['calendar-events'],
    queryFn: () => api.getCalendarEvents(),
    retry: 1,
  });

  const timetableQuery = useQuery({
    queryKey: ['calendar-timetable'],
    queryFn: () => api.getTimetableSlots(),
    retry: 1,
  });

  useGsapReveal(rootRef, [activeTab, eventsQuery.isLoading, timetableQuery.isLoading]);

  const events = eventsQuery.data || [];
  const slots = timetableQuery.data || [];

  const semesters = useMemo(
    () => Array.from(new Set([...events.map((e) => e.semester), ...slots.map((s) => s.semester)])).sort(),
    [events, slots]
  );

  const sections = useMemo(
    () => Array.from(new Set(slots.map((s) => s.section))).sort(),
    [slots]
  );

  const filteredEvents = useMemo(() => {
    return events.filter((e) => {
      if (semesterFilter !== 'ALL' && e.semester !== semesterFilter) return false;
      if (eventFilter !== 'ALL' && e.event_type !== eventFilter) return false;
      return true;
    });
  }, [events, semesterFilter, eventFilter]);

  const nextExam = useMemo(() => {
    const upcoming = events
      .filter((e) => ['EXAM', 'DEADLINE', 'LAB'].includes(e.event_type) && daysUntil(e.end_date || e.start_date) >= 0)
      .sort((a, b) => a.start_date.localeCompare(b.start_date));
    return upcoming[0] || null;
  }, [events]);

  const effectiveSection =
    selectedSection !== 'ALL' ? selectedSection : sections[0] || 'ALL';

  const sectionSlots = useMemo(() => {
    return slots.filter((s) => effectiveSection === 'ALL' || s.section === effectiveSection);
  }, [slots, effectiveSection]);

  const dailySlots = useMemo(() => {
    return sectionSlots
      .filter((s) => s.day_of_week === activeDay)
      .sort((a, b) => a.start_time.localeCompare(b.start_time) || a.period_number - b.period_number);
  }, [sectionSlots, activeDay]);

  const currentHHMM = getCurrentHHMM();
  const realTodayWeekday = new Date().toLocaleDateString('en-US', { weekday: 'long' });

  // Monthly grid generation
  const calendarDays = useMemo(() => {
    const year = monthCursor.getFullYear();
    const month = monthCursor.getMonth();
    const first = new Date(year, month, 1);
    const startOffset = first.getDay(); // 0=Sun
    const daysInMonth = new Date(year, month + 1, 0).getDate();
    const cells: Array<{ date: Date; iso: string; inMonth: boolean; events: CalendarEventItem[] }> = [];

    for (let i = 0; i < 42; i++) {
      const d = new Date(year, month, i - startOffset + 1);
      const iso = toIsoDate(d);
      const dayEvents = filteredEvents.filter((ev) => {
        const end = ev.end_date || ev.start_date;
        return iso >= ev.start_date && iso <= end;
      });
      cells.push({ date: d, iso, inMonth: d.getMonth() === month, events: dayEvents });
      if (i >= startOffset + daysInMonth - 1 && (i + 1) % 7 === 0) break;
    }
    return cells;
  }, [monthCursor, filteredEvents]);

  const selectedDayEvents = useMemo(() => {
    return filteredEvents.filter((ev) => {
      const end = ev.end_date || ev.start_date;
      return selectedDayIso >= ev.start_date && selectedDayIso <= end;
    });
  }, [filteredEvents, selectedDayIso]);

  const invalidateAll = () => {
    void queryClient.invalidateQueries({ queryKey: ['calendar-events'] });
    void queryClient.invalidateQueries({ queryKey: ['calendar-timetable'] });
    void queryClient.invalidateQueries({ queryKey: ['calendar-summary'] });
  };

  const openNewEvent = (presetDate?: string) => {
    const dt = presetDate || selectedDayIso || toIsoDate(new Date());
    setEditingEvent(null);
    setEvSemester(semesterFilter !== 'ALL' ? semesterFilter : semesters[0] || 'Current Semester');
    setEvTitle('');
    setEvType('EXAM');
    setEvStart(dt);
    setEvEnd(dt);
    setEvNotes('');
    setEvError(null);
    setEventModalOpen(true);
  };

  const openEditEvent = (ev: CalendarEventItem) => {
    setEditingEvent(ev);
    setEvSemester(ev.semester);
    setEvTitle(ev.title);
    setEvType(ev.event_type);
    setEvStart(ev.start_date);
    setEvEnd(ev.end_date || ev.start_date);
    setEvNotes(ev.notes || '');
    setEvError(null);
    setEventModalOpen(true);
  };

  const handleSaveEvent = async (e: React.FormEvent) => {
    e.preventDefault();
    setEvError(null);
    if (!evTitle.trim()) {
      setEvError('Please enter an event title.');
      return;
    }
    if (evEnd < evStart) {
      setEvError('End date cannot be earlier than start date.');
      return;
    }
    try {
      setEvSaving(true);
      const payload = {
        semester: evSemester.trim() || 'Current Semester',
        title: evTitle.trim(),
        event_type: evType,
        start_date: evStart,
        end_date: evEnd,
        notes: evNotes.trim() || undefined,
      };
      if (editingEvent) {
        await api.updateCalendarEvent(editingEvent.id, payload);
      } else {
        await api.createCalendarEvent(payload);
      }
      invalidateAll();
      setEventModalOpen(false);
    } catch (err: any) {
      setEvError(err?.message || 'Could not save calendar event.');
    } finally {
      setEvSaving(false);
    }
  };

  const handleDeleteEvent = async (id: number) => {
    try {
      await api.deleteCalendarEvent(id);
      invalidateAll();
    } catch (err: any) {
      setNotice(err?.message || 'Could not delete event.');
    }
  };

  const openNewSlot = () => {
    setEditingSlot(null);
    setSlSemester(semesters[0] || 'Current Semester');
    setSlSection(effectiveSection !== 'ALL' ? effectiveSection : 'CSE-A');
    setSlDay(activeDay);
    setSlPeriod(String(dailySlots.length + 1));
    setSlStart('09:00');
    setSlEnd('09:50');
    setSlSubject('');
    setSlCode('');
    setSlFaculty('');
    setSlRoom('');
    setSlType('LECTURE');
    setSlError(null);
    setSlotModalOpen(true);
  };

  const openEditSlot = (slot: TimetableSlotItem) => {
    setEditingSlot(slot);
    setSlSemester(slot.semester);
    setSlSection(slot.section);
    setSlDay(slot.day_of_week);
    setSlPeriod(String(slot.period_number));
    setSlStart(slot.start_time);
    setSlEnd(slot.end_time);
    setSlSubject(slot.subject_name);
    setSlCode(slot.subject_code || '');
    setSlFaculty(slot.faculty || '');
    setSlRoom(slot.room || '');
    setSlType(slot.slot_type);
    setSlError(null);
    setSlotModalOpen(true);
  };

  const handleSaveSlot = async (e: React.FormEvent) => {
    e.preventDefault();
    setSlError(null);
    if (!slSubject.trim()) {
      setSlError('Please enter a subject name.');
      return;
    }
    if (slEnd <= slStart) {
      setSlError('End time must be after start time.');
      return;
    }
    try {
      setSlSaving(true);
      const payload = {
        semester: slSemester.trim() || 'Current Semester',
        section: slSection.trim() || 'CSE-A',
        day_of_week: slDay,
        period_number: Math.max(1, Math.min(12, Number(slPeriod) || 1)),
        start_time: slStart,
        end_time: slEnd,
        subject_name: slSubject.trim(),
        subject_code: slCode.trim() || undefined,
        faculty: slFaculty.trim() || undefined,
        room: slRoom.trim() || undefined,
        slot_type: slType,
      };
      if (editingSlot) {
        await api.updateTimetableSlot(editingSlot.id, payload);
      } else {
        await api.createTimetableSlot(payload);
      }
      setSelectedSection(payload.section);
      setActiveDay(payload.day_of_week);
      invalidateAll();
      setSlotModalOpen(false);
    } catch (err: any) {
      setSlError(err?.message || 'Could not save timetable period.');
    } finally {
      setSlSaving(false);
    }
  };

  const handleDeleteSlot = async (id: number) => {
    try {
      await api.deleteTimetableSlot(id);
      invalidateAll();
    } catch (err: any) {
      setNotice(err?.message || 'Could not delete period.');
    }
  };

  const openUploadModal = (target: 'calendar' | 'timetable') => {
    setUploadTarget(target);
    setUploadFile(null);
    setUploadSemester(
      semesterFilter !== 'ALL' ? semesterFilter : semesters[0] || 'Current Semester'
    );
    setUploadSection(effectiveSection !== 'ALL' ? effectiveSection : 'CSE-A');
    setUploadReplace(false);
    setUploadFeedback(null);
    setUploadError(null);
    setUploadModalOpen(true);
  };

  const handleImportFile = async (e: React.FormEvent) => {
    e.preventDefault();
    setUploadError(null);
    setUploadFeedback(null);
    if (!uploadFile) {
      setUploadError('Please choose a PDF, CSV, document, or image file.');
      return;
    }
    try {
      setUploading(true);
      if (uploadTarget === 'calendar') {
        const res = await api.importCalendarFile(uploadFile, {
          semester: uploadSemester.trim() || 'Current Semester',
          replace_semester: uploadReplace,
        });
        setUploadFeedback(
          `Imported ${res.imported_count} event${res.imported_count === 1 ? '' : 's'} from ${res.filename}.`
        );
      } else {
        const res = await api.importTimetableFile(uploadFile, {
          semester: uploadSemester.trim() || 'Current Semester',
          section: uploadSection.trim() || 'CSE-A',
          replace_section: uploadReplace,
        });
        setSelectedSection(uploadSection.trim() || 'CSE-A');
        setUploadFeedback(
          `Imported ${res.imported_count} period${res.imported_count === 1 ? '' : 's'} from ${res.filename}.`
        );
      }
      invalidateAll();
      setTimeout(() => setUploadModalOpen(false), 750);
    } catch (err: any) {
      setUploadError(err?.message || 'File import failed.');
    } finally {
      setUploading(false);
    }
  };

  const handleDownloadSampleCsv = () => {
    const blob = new Blob([SAMPLE_CSV], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'section-timetable-sample.csv';
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };

  const handleExportIcs = async () => {
    try {
      await api.downloadCalendarIcs(semesterFilter !== 'ALL' ? semesterFilter : undefined);
      setNotice('Exported academic-calendar.ics for Google or Apple Calendar.');
      setTimeout(() => setNotice(null), 3500);
    } catch (err: any) {
      setNotice(err?.message || 'Could not export calendar.');
    }
  };

  const todayIso = toIsoDate(new Date());
  const monthTitle = monthCursor.toLocaleDateString('en-IN', { month: 'long', year: 'numeric' });

  return (
    <div ref={rootRef} className="flex-1 overflow-y-auto overflow-x-hidden bg-canvas p-4 md:p-7">
      <div className="max-w-[1380px] mx-auto space-y-5">
        <div data-gsap="hero">
          <PageHeader
            eyebrow="Semester Planner"
            title="Academic Calendar & Section Timetable"
            description="Upload your semester calendar or timetable (PDF, CSV, DOCX, TXT, PNG/JPG) — or add entries manually."
            action={
              <div className="flex flex-wrap items-center gap-2">
                {activeTab === 'calendar' ? (
                  <>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => openUploadModal('calendar')}
                    >
                      <Upload size={13} />
                      <span>Upload File / Image</span>
                    </Button>
                    <Button type="button" variant="outline" size="sm" onClick={() => void handleExportIcs()}>
                      <Download size={13} />
                      <span>Export .ICS</span>
                    </Button>
                    <Button type="button" size="sm" onClick={() => openNewEvent()}>
                      <Plus size={14} />
                      <span>Add Event</span>
                    </Button>
                  </>
                ) : (
                  <>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => openUploadModal('timetable')}
                    >
                      <Upload size={13} />
                      <span>Upload File / Image</span>
                    </Button>
                    <Button type="button" size="sm" onClick={openNewSlot}>
                      <Plus size={14} />
                      <span>Add Period</span>
                    </Button>
                  </>
                )}
              </div>
            }
          />
        </div>

        {notice && (
          <div className="rounded-xl border border-focus/30 bg-focus/10 px-4 py-2 text-xs text-focus flex items-center justify-between">
            <span>{notice}</span>
            <button type="button" onClick={() => setNotice(null)} aria-label="Dismiss notice">
              <X size={14} />
            </button>
          </div>
        )}

        {/* Section Switcher: Semester Calendar vs Section Timetable */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="inline-flex p-1 rounded-xl border border-border bg-surface-muted/50">
            <button
              type="button"
              onClick={() => setActiveTab('calendar')}
              className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors ${
                activeTab === 'calendar'
                  ? 'bg-focus text-white shadow-sm'
                  : 'text-ink-muted hover:text-ink'
              }`}
            >
              <CalendarDays size={14} />
              <span>Semester Calendar</span>
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('timetable')}
              className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors ${
                activeTab === 'timetable'
                  ? 'bg-focus text-white shadow-sm'
                  : 'text-ink-muted hover:text-ink'
              }`}
            >
              <Clock size={14} />
              <span>Section Timetable</span>
            </button>
          </div>

          {activeTab === 'calendar' && semesters.length > 0 && (
            <div className="flex items-center gap-1.5 flex-wrap">
              <Button
                type="button"
                variant={semesterFilter === 'ALL' ? 'default' : 'outline'}
                size="sm"
                onClick={() => setSemesterFilter('ALL')}
                className="rounded-full h-7"
              >
                All Semesters
              </Button>
              {semesters.map((sem) => (
                <Button
                  key={sem}
                  type="button"
                  variant={semesterFilter === sem ? 'default' : 'outline'}
                  size="sm"
                  onClick={() => setSemesterFilter(sem)}
                  className="rounded-full h-7"
                >
                  {sem}
                </Button>
              ))}
            </div>
          )}

          {activeTab === 'timetable' && (
            <div className="flex flex-wrap items-center gap-2">
              {sections.length > 0 && (
                <select
                  value={effectiveSection}
                  onChange={(e) => setSelectedSection(e.target.value)}
                  aria-label="Select section"
                  className="h-8 rounded-lg border border-border bg-surface px-2.5 text-xs font-medium text-ink focus:outline-none focus:border-focus"
                >
                  {sections.map((sec) => (
                    <option key={sec} value={sec}>
                      {sec}
                    </option>
                  ))}
                </select>
              )}
              <div className="inline-flex p-0.5 rounded-lg border border-border bg-surface-muted/50 text-[11px]">
                <button
                  type="button"
                  onClick={() => setTimetableView('daily')}
                  className={`px-2.5 py-1 rounded-md font-semibold ${
                    timetableView === 'daily' ? 'bg-surface text-ink shadow-sm' : 'text-ink-muted'
                  }`}
                >
                  Daily
                </button>
                <button
                  type="button"
                  onClick={() => setTimetableView('weekly')}
                  className={`px-2.5 py-1 rounded-md font-semibold ${
                    timetableView === 'weekly' ? 'bg-surface text-ink shadow-sm' : 'text-ink-muted'
                  }`}
                >
                  Weekly
                </button>
              </div>
            </div>
          )}
        </div>

        {/* ================================================================ */}
        {/* TAB 1: SEMESTER ACADEMIC CALENDAR                                */}
        {/* ================================================================ */}
        {activeTab === 'calendar' && (
          eventsQuery.isLoading ? (
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
              <Card className="lg:col-span-8 p-6 space-y-4">
                <Skeleton className="h-6 w-48" />
                <Skeleton className="h-72 w-full" />
              </Card>
              <Card className="lg:col-span-4 p-6 space-y-3">
                <Skeleton className="h-24 w-full" />
                <Skeleton className="h-44 w-full" />
              </Card>
            </div>
          ) : eventsQuery.isError ? (
            <Card variant="subtle" className="p-10 text-center max-w-lg mx-auto space-y-3 border-weak/30 bg-weak/5">
              <AlertTriangle size={28} className="mx-auto text-weak" />
              <h3 className="font-heading font-bold text-base text-ink">
                Unable to Load Academic Calendar
              </h3>
              <p className="text-xs text-ink-muted">
                {(eventsQuery.error as Error)?.message || 'Failed to load calendar events.'}
              </p>
              <Button type="button" onClick={() => void eventsQuery.refetch()}>
                <RefreshCw size={13} />
                <span>Retry</span>
              </Button>
            </Card>
          ) : (
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 md:gap-5">
              {/* Monthly Calendar Grid */}
              <Card data-gsap="reveal" className="lg:col-span-8 p-0">
                <CardHeader className="flex-row items-center justify-between space-y-0 pb-3">
                  <div className="flex items-center gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="icon"
                      aria-label="Previous month"
                      onClick={() =>
                        setMonthCursor(
                          (m) => new Date(m.getFullYear(), m.getMonth() - 1, 1)
                        )
                      }
                    >
                      <ChevronLeft size={15} />
                    </Button>
                    <CardTitle className="min-w-[140px] text-center">{monthTitle}</CardTitle>
                    <Button
                      type="button"
                      variant="outline"
                      size="icon"
                      aria-label="Next month"
                      onClick={() =>
                        setMonthCursor(
                          (m) => new Date(m.getFullYear(), m.getMonth() + 1, 1)
                        )
                      }
                    >
                      <ChevronRight size={15} />
                    </Button>
                  </div>
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    onClick={() => {
                      const n = new Date();
                      setMonthCursor(new Date(n.getFullYear(), n.getMonth(), 1));
                      setSelectedDayIso(toIsoDate(n));
                    }}
                  >
                    Today
                  </Button>
                </CardHeader>
                <Separator />
                <CardContent className="pt-4 space-y-3">
                  {/* Weekday header */}
                  <div className="grid grid-cols-7 gap-1 text-center text-[10px] font-mono uppercase tracking-wider text-ink-muted">
                    {['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].map((d) => (
                      <div key={d} className="py-1">
                        {d}
                      </div>
                    ))}
                  </div>

                  {/* Day cells */}
                  <div className="grid grid-cols-7 gap-1">
                    {calendarDays.map((cell) => {
                      const isToday = cell.iso === todayIso;
                      const isSelected = cell.iso === selectedDayIso;
                      return (
                        <button
                          key={cell.iso}
                          type="button"
                          onClick={() => setSelectedDayIso(cell.iso)}
                          className={`min-h-[58px] sm:min-h-[70px] rounded-xl border p-1.5 text-left flex flex-col justify-between transition-colors ${
                            isSelected
                              ? 'border-focus bg-focus/10'
                              : isToday
                              ? 'border-focus/50 bg-surface-muted/50'
                              : cell.inMonth
                              ? 'border-border/60 bg-surface/40 hover:border-focus/35'
                              : 'border-transparent bg-transparent opacity-40'
                          }`}
                        >
                          <span
                            className={`text-[11px] font-mono font-semibold ${
                              isToday ? 'text-focus' : 'text-ink'
                            }`}
                          >
                            {cell.date.getDate()}
                          </span>
                          <div className="space-y-0.5 overflow-hidden">
                            {cell.events.slice(0, 2).map((ev) => (
                              <div
                                key={ev.id}
                                className="flex items-center gap-1 rounded px-1 py-0.5 bg-surface-muted/80 text-[9px] text-ink truncate"
                                title={ev.title}
                              >
                                <span
                                  className={`h-1.5 w-1.5 rounded-full flex-shrink-0 ${
                                    EVENT_DOT_CLASS[ev.event_type] || 'bg-focus'
                                  }`}
                                />
                                <span className="truncate hidden sm:inline">{ev.title}</span>
                              </div>
                            ))}
                            {cell.events.length > 2 && (
                              <span className="text-[9px] font-mono text-ink-muted block">
                                +{cell.events.length - 2} more
                              </span>
                            )}
                          </div>
                        </button>
                      );
                    })}
                  </div>

                  {/* Filter legend */}
                  <div className="flex flex-wrap items-center gap-1.5 pt-2 border-t border-border/60">
                    <Button
                      type="button"
                      size="sm"
                      variant={eventFilter === 'ALL' ? 'default' : 'outline'}
                      onClick={() => setEventFilter('ALL')}
                      className="rounded-full h-6 px-2.5 text-[10px]"
                    >
                      All
                    </Button>
                    {EVENT_TYPES.map((t) => (
                      <Button
                        key={t}
                        type="button"
                        size="sm"
                        variant={eventFilter === t ? 'default' : 'outline'}
                        onClick={() => setEventFilter(t)}
                        className="rounded-full h-6 px-2.5 text-[10px]"
                      >
                        <span className={`h-1.5 w-1.5 rounded-full ${EVENT_DOT_CLASS[t]}`} />
                        <span>{t}</span>
                      </Button>
                    ))}
                  </div>
                </CardContent>
              </Card>

              {/* Right Column: Next Exam Countdown + Selected Day / Upcoming List */}
              <div className="lg:col-span-4 space-y-4">
                <Card variant="hero" data-gsap="reveal" className="p-5 space-y-2.5">
                  <div className="flex items-center justify-between">
                    <span className="text-[10px] font-mono uppercase tracking-[0.14em] text-focus font-semibold">
                      Next Exam / Milestone
                    </span>
                    <CalendarIcon size={15} className="text-focus" />
                  </div>
                  {nextExam ? (
                    <>
                      <p className="font-heading font-bold text-lg text-ink leading-snug">
                        {nextExam.title}
                      </p>
                      <div className="flex items-center justify-between">
                        <span className="text-xs text-ink-muted font-mono">
                          {formatReadableDate(nextExam.start_date)}
                        </span>
                        <Badge variant={EVENT_BADGE_VARIANT[nextExam.event_type]}>
                          {Math.max(0, daysUntil(nextExam.start_date)) === 0
                            ? 'Today'
                            : `${daysUntil(nextExam.start_date)} day${
                                daysUntil(nextExam.start_date) === 1 ? '' : 's'
                              } left`}
                        </Badge>
                      </div>
                    </>
                  ) : (
                    <p className="text-xs text-ink-muted">
                      Add or upload your Mid-1, Mid-2, Lab, or Semester Final dates to see live
                      countdowns here.
                    </p>
                  )}
                </Card>

                <Card data-gsap="reveal" className="p-5 space-y-3">
                  <div className="flex items-center justify-between">
                    <div>
                      <h3 className="font-heading font-bold text-sm text-ink">
                        {formatReadableDate(selectedDayIso)}
                      </h3>
                      <p className="text-[11px] text-ink-muted">Events on selected date</p>
                    </div>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => openNewEvent(selectedDayIso)}
                    >
                      <Plus size={12} />
                      <span>Add</span>
                    </Button>
                  </div>
                  <div className="space-y-2">
                    {selectedDayEvents.length > 0 ? (
                      selectedDayEvents.map((ev) => (
                        <div
                          key={ev.id}
                          className="rounded-xl border border-border/80 bg-surface-muted/40 p-3 space-y-1"
                        >
                          <div className="flex items-start justify-between gap-2">
                            <p className="text-xs font-semibold text-ink">{ev.title}</p>
                            <div className="flex items-center gap-1 flex-shrink-0">
                              <button
                                type="button"
                                onClick={() => openEditEvent(ev)}
                                aria-label={`Edit ${ev.title}`}
                                className="p-1 rounded hover:bg-surface text-ink-muted hover:text-focus"
                              >
                                <Edit2 size={12} />
                              </button>
                              <button
                                type="button"
                                onClick={() => void handleDeleteEvent(ev.id)}
                                aria-label={`Delete ${ev.title}`}
                                className="p-1 rounded hover:bg-surface text-ink-muted hover:text-weak"
                              >
                                <Trash2 size={12} />
                              </button>
                            </div>
                          </div>
                          <div className="flex items-center gap-2 flex-wrap">
                            <Badge variant={EVENT_BADGE_VARIANT[ev.event_type]} className="text-[10px]">
                              {ev.event_type}
                            </Badge>
                            <span className="text-[10px] font-mono text-ink-muted">{ev.semester}</span>
                          </div>
                          {ev.notes && <p className="text-[11px] text-ink-muted">{ev.notes}</p>}
                        </div>
                      ))
                    ) : (
                      <p className="text-xs text-ink-muted py-2">No events on this date.</p>
                    )}
                  </div>
                </Card>

                <Card data-gsap="reveal" className="p-5 space-y-3">
                  <div className="flex items-center justify-between">
                    <h3 className="font-heading font-bold text-sm text-ink">
                      All Semester Events ({filteredEvents.length})
                    </h3>
                  </div>
                  <div className="space-y-2 max-h-[260px] overflow-y-auto pr-1">
                    {filteredEvents.length > 0 ? (
                      filteredEvents.map((ev) => (
                        <div
                          key={ev.id}
                          className="flex items-center justify-between gap-2 p-2.5 rounded-xl border border-border/60 bg-surface-muted/30"
                        >
                          <div className="min-w-0">
                            <p className="text-xs font-medium text-ink truncate">{ev.title}</p>
                            <p className="text-[10px] font-mono text-ink-muted">
                              {formatReadableDate(ev.start_date)}
                              {ev.end_date && ev.end_date !== ev.start_date
                                ? ` → ${formatReadableDate(ev.end_date)}`
                                : ''}
                            </p>
                          </div>
                          <div className="flex items-center gap-1 flex-shrink-0">
                            <Badge variant={EVENT_BADGE_VARIANT[ev.event_type]} className="text-[9px] px-1.5">
                              {ev.event_type}
                            </Badge>
                            <button
                              type="button"
                              onClick={() => void handleDeleteEvent(ev.id)}
                              aria-label={`Delete ${ev.title}`}
                              className="p-1 rounded hover:bg-surface text-ink-muted hover:text-weak"
                            >
                              <Trash2 size={12} />
                            </button>
                          </div>
                        </div>
                      ))
                    ) : (
                      <div className="rounded-xl border border-dashed border-border p-5 text-center space-y-2">
                        <p className="text-xs text-ink-muted">
                          No semester dates added yet. Upload a PDF, CSV, or image, or add events
                          manually.
                        </p>
                        <Button type="button" size="sm" onClick={() => openNewEvent()}>
                          <Plus size={12} />
                          <span>Add First Event</span>
                        </Button>
                      </div>
                    )}
                  </div>
                </Card>
              </div>
            </div>
          )
        )}

        {/* ================================================================ */}
        {/* TAB 2: DAILY SECTION TIMETABLE                                   */}
        {/* ================================================================ */}
        {activeTab === 'timetable' && (
          timetableQuery.isLoading ? (
            <Card className="p-6 space-y-3">
              <Skeleton className="h-9 w-full" />
              <Skeleton className="h-16 w-full" />
              <Skeleton className="h-16 w-full" />
            </Card>
          ) : timetableQuery.isError ? (
            <Card variant="subtle" className="p-10 text-center max-w-lg mx-auto space-y-3 border-weak/30 bg-weak/5">
              <AlertTriangle size={28} className="mx-auto text-weak" />
              <h3 className="font-heading font-bold text-base text-ink">
                Unable to Load Timetable
              </h3>
              <p className="text-xs text-ink-muted">
                {(timetableQuery.error as Error)?.message || 'Failed to load timetable slots.'}
              </p>
              <Button type="button" onClick={() => void timetableQuery.refetch()}>
                <RefreshCw size={13} />
                <span>Retry</span>
              </Button>
            </Card>
          ) : sectionSlots.length === 0 ? (
            <Card variant="subtle" data-gsap="reveal" className="p-10 text-center max-w-xl mx-auto space-y-4 border-dashed">
              <Clock size={30} className="mx-auto text-focus" />
              <div className="space-y-1">
                <h3 className="font-heading font-bold text-base text-ink">
                  No Section Timetable Added Yet
                </h3>
                <p className="text-xs text-ink-muted">
                  Upload your section timetable as PNG, JPG, PDF, CSV, DOCX, or TXT — or add
                  periods manually.
                </p>
              </div>
              <div className="flex flex-wrap items-center justify-center gap-2">
                <Button type="button" onClick={() => openUploadModal('timetable')}>
                  <Upload size={14} />
                  <span>Upload File / Image</span>
                </Button>
                <Button type="button" variant="outline" onClick={openNewSlot}>
                  <Plus size={14} />
                  <span>Add Period</span>
                </Button>
                <Button type="button" variant="ghost" onClick={handleDownloadSampleCsv}>
                  <Download size={14} />
                  <span>Sample CSV</span>
                </Button>
              </div>
            </Card>
          ) : timetableView === 'daily' ? (
            <div className="space-y-4">
              {/* Day Selector Strip */}
              <div className="flex items-center gap-1.5 overflow-x-auto pb-1">
                {WEEKDAYS.map((day) => {
                  const isToday = day === realTodayWeekday;
                  const count = sectionSlots.filter((s) => s.day_of_week === day).length;
                  return (
                    <Button
                      key={day}
                      type="button"
                      size="sm"
                      variant={activeDay === day ? 'default' : 'outline'}
                      onClick={() => setActiveDay(day)}
                      className="rounded-full flex-shrink-0"
                    >
                      <span>{day.slice(0, 3)}</span>
                      {isToday && <span className="h-1.5 w-1.5 rounded-full bg-good" />}
                      <span className="font-mono text-[10px] opacity-75">{count}</span>
                    </Button>
                  );
                })}
              </div>

              <div className="space-y-3">
                {dailySlots.length > 0 ? (
                  dailySlots.map((slot) => {
                    const isNow =
                      slot.day_of_week === realTodayWeekday &&
                      currentHHMM >= slot.start_time &&
                      currentHHMM <= slot.end_time;
                    return (
                      <Card
                        key={slot.id}
                        data-gsap="reveal"
                        variant={isNow ? 'hero' : 'default'}
                        className="p-4 md:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                      >
                        <div className="flex items-start sm:items-center gap-4 min-w-0">
                          <div className="rounded-xl border border-border bg-surface-muted/60 px-3 py-2 text-center min-w-[96px] flex-shrink-0">
                            <p className="font-mono text-xs font-bold text-ink">{slot.start_time}</p>
                            <p className="font-mono text-[10px] text-ink-muted">{slot.end_time}</p>
                          </div>
                          <div className="min-w-0 space-y-1">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-mono text-[10px] text-ink-muted">
                                P{slot.period_number}
                              </span>
                              <Badge variant={SLOT_BADGE_VARIANT[slot.slot_type]} className="text-[10px]">
                                {slot.slot_type}
                              </Badge>
                              {isNow && (
                                <Badge variant="success" className="text-[10px]">
                                  <span className="h-1.5 w-1.5 rounded-full bg-good animate-pulse" />
                                  Now
                                </Badge>
                              )}
                              {slot.subject_code && (
                                <span className="font-mono text-[10px] text-focus">
                                  {slot.subject_code}
                                </span>
                              )}
                            </div>
                            <h4 className="font-heading font-bold text-sm md:text-base text-ink truncate">
                              {slot.subject_name}
                            </h4>
                            <div className="flex flex-wrap items-center gap-3 text-[11px] text-ink-muted">
                              {slot.faculty && (
                                <span className="flex items-center gap-1">
                                  <UserIcon size={11} />
                                  {slot.faculty}
                                </span>
                              )}
                              {slot.room && (
                                <span className="flex items-center gap-1 font-mono">
                                  <MapPin size={11} />
                                  {slot.room}
                                </span>
                              )}
                            </div>
                          </div>
                        </div>
                        <div className="flex items-center gap-1.5 self-end sm:self-center flex-shrink-0">
                          <Button
                            type="button"
                            variant="outline"
                            size="icon"
                            aria-label={`Edit ${slot.subject_name}`}
                            onClick={() => openEditSlot(slot)}
                          >
                            <Edit2 size={13} />
                          </Button>
                          <Button
                            type="button"
                            variant="outline"
                            size="icon"
                            aria-label={`Delete ${slot.subject_name}`}
                            onClick={() => void handleDeleteSlot(slot.id)}
                            className="hover:text-weak hover:border-weak/40"
                          >
                            <Trash2 size={13} />
                          </Button>
                        </div>
                      </Card>
                    );
                  })
                ) : (
                  <Card variant="subtle" className="p-8 text-center text-xs text-ink-muted border-dashed">
                    No classes scheduled for {activeDay} ({effectiveSection}).
                  </Card>
                )}
              </div>
            </div>
          ) : (
            /* Weekly Grid View */
            <Card data-gsap="reveal" className="p-0">
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left border-collapse min-w-[780px]">
                  <thead className="bg-surface-muted/60 border-b border-border">
                    <tr>
                      {WEEKDAYS.map((day) => (
                        <th
                          key={day}
                          className={`px-3 py-2.5 font-heading font-semibold ${
                            day === realTodayWeekday ? 'text-focus' : 'text-ink'
                          }`}
                        >
                          {day}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    <tr className="align-top">
                      {WEEKDAYS.map((day) => {
                        const dayItems = sectionSlots
                          .filter((s) => s.day_of_week === day)
                          .sort((a, b) => a.start_time.localeCompare(b.start_time));
                        return (
                          <td key={day} className="p-2 border-r border-border/50 last:border-r-0 space-y-2">
                            {dayItems.length > 0 ? (
                              dayItems.map((slot) => (
                                <button
                                  key={slot.id}
                                  type="button"
                                  onClick={() => openEditSlot(slot)}
                                  className="w-full text-left rounded-xl border border-border/70 bg-surface-muted/40 hover:border-focus/40 p-2 space-y-0.5 transition-colors mb-2 block"
                                >
                                  <p className="font-mono text-[10px] text-focus">
                                    {slot.start_time}–{slot.end_time}
                                  </p>
                                  <p className="font-semibold text-[11px] text-ink leading-tight">
                                    {slot.subject_name}
                                  </p>
                                  {slot.room && (
                                    <p className="font-mono text-[9px] text-ink-muted">{slot.room}</p>
                                  )}
                                </button>
                              ))
                            ) : (
                              <span className="text-[10px] text-ink-muted/70 px-1">—</span>
                            )}
                          </td>
                        );
                      })}
                    </tr>
                  </tbody>
                </table>
              </div>
            </Card>
          )
        )}
      </div>

      {/* Add/Edit Calendar Event Dialog */}
      <Dialog.Root open={eventModalOpen} onOpenChange={setEventModalOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/55 backdrop-blur-sm" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[92vw] max-w-md -translate-x-1/2 -translate-y-1/2 rounded-3xl border border-border bg-surface p-6 shadow-2xl space-y-4 focus:outline-none">
            <div className="flex items-center justify-between">
              <Dialog.Title className="font-heading font-bold text-base text-ink">
                {editingEvent ? 'Edit Semester Event' : 'Add Semester Event'}
              </Dialog.Title>
              <Dialog.Close asChild>
                <Button type="button" variant="ghost" size="icon" aria-label="Close">
                  <X size={16} />
                </Button>
              </Dialog.Close>
            </div>
            <Dialog.Description className="text-xs text-ink-muted">
              Enter dates from your semester academic calendar.
            </Dialog.Description>
            {evError && (
              <div className="rounded-xl border border-weak/30 bg-weak/10 px-3 py-2 text-xs text-weak">
                {evError}
              </div>
            )}
            <form onSubmit={handleSaveEvent} className="space-y-3 text-xs">
              <div>
                <label className="block font-semibold text-ink mb-1">Event Title *</label>
                <Input
                  value={evTitle}
                  onChange={(e) => setEvTitle(e.target.value)}
                  placeholder="e.g. Mid-1 Examinations"
                  required
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-ink mb-1">Semester *</label>
                  <Input
                    value={evSemester}
                    onChange={(e) => setEvSemester(e.target.value)}
                    placeholder="e.g. III-I Sem"
                    required
                  />
                </div>
                <div>
                  <label className="block font-semibold text-ink mb-1">Category *</label>
                  <select
                    value={evType}
                    onChange={(e) => setEvType(e.target.value as CalendarEventType)}
                    className="flex h-10 w-full rounded-xl border border-border bg-canvas/70 px-3 text-xs text-ink focus:outline-none focus:border-focus"
                  >
                    {EVENT_TYPES.map((t) => (
                      <option key={t} value={t}>
                        {t}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-ink mb-1">Start Date *</label>
                  <Input type="date" value={evStart} onChange={(e) => setEvStart(e.target.value)} required />
                </div>
                <div>
                  <label className="block font-semibold text-ink mb-1">End Date</label>
                  <Input type="date" value={evEnd} onChange={(e) => setEvEnd(e.target.value)} />
                </div>
              </div>
              <div>
                <label className="block font-semibold text-ink mb-1">Notes (Optional)</label>
                <Input
                  value={evNotes}
                  onChange={(e) => setEvNotes(e.target.value)}
                  placeholder="Syllabus units, circular note, timings..."
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <Button type="button" variant="outline" onClick={() => setEventModalOpen(false)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={evSaving}>
                  {evSaving ? 'Saving...' : editingEvent ? 'Save Changes' : 'Add Event'}
                </Button>
              </div>
            </form>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      {/* Add/Edit Timetable Period Dialog */}
      <Dialog.Root open={slotModalOpen} onOpenChange={setSlotModalOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/55 backdrop-blur-sm" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[92vw] max-w-lg -translate-x-1/2 -translate-y-1/2 rounded-3xl border border-border bg-surface p-6 shadow-2xl space-y-4 focus:outline-none max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between">
              <Dialog.Title className="font-heading font-bold text-base text-ink">
                {editingSlot ? 'Edit Class Period' : 'Add Class Period'}
              </Dialog.Title>
              <Dialog.Close asChild>
                <Button type="button" variant="ghost" size="icon" aria-label="Close">
                  <X size={16} />
                </Button>
              </Dialog.Close>
            </div>
            <Dialog.Description className="text-xs text-ink-muted">
              Add a period to your section's daily timetable.
            </Dialog.Description>
            {slError && (
              <div className="rounded-xl border border-weak/30 bg-weak/10 px-3 py-2 text-xs text-weak">
                {slError}
              </div>
            )}
            <form onSubmit={handleSaveSlot} className="space-y-3 text-xs">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-ink mb-1">Section *</label>
                  <Input value={slSection} onChange={(e) => setSlSection(e.target.value)} placeholder="e.g. CSE-A" required />
                </div>
                <div>
                  <label className="block font-semibold text-ink mb-1">Semester *</label>
                  <Input value={slSemester} onChange={(e) => setSlSemester(e.target.value)} placeholder="e.g. III-I Sem" required />
                </div>
              </div>
              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label className="block font-semibold text-ink mb-1">Day *</label>
                  <select
                    value={slDay}
                    onChange={(e) => setSlDay(e.target.value)}
                    className="flex h-10 w-full rounded-xl border border-border bg-canvas/70 px-2.5 text-xs text-ink focus:outline-none focus:border-focus"
                  >
                    {WEEKDAYS.map((d) => (
                      <option key={d} value={d}>
                        {d}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block font-semibold text-ink mb-1">Period #</label>
                  <Input type="number" min={1} max={12} value={slPeriod} onChange={(e) => setSlPeriod(e.target.value)} />
                </div>
                <div>
                  <label className="block font-semibold text-ink mb-1">Type</label>
                  <select
                    value={slType}
                    onChange={(e) => setSlType(e.target.value as TimetableSlotType)}
                    className="flex h-10 w-full rounded-xl border border-border bg-canvas/70 px-2.5 text-xs text-ink focus:outline-none focus:border-focus"
                  >
                    {SLOT_TYPES.map((t) => (
                      <option key={t} value={t}>
                        {t}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-ink mb-1">Start Time *</label>
                  <Input type="time" value={slStart} onChange={(e) => setSlStart(e.target.value)} required />
                </div>
                <div>
                  <label className="block font-semibold text-ink mb-1">End Time *</label>
                  <Input type="time" value={slEnd} onChange={(e) => setSlEnd(e.target.value)} required />
                </div>
              </div>
              <div className="grid grid-cols-3 gap-3">
                <div className="col-span-2">
                  <label className="block font-semibold text-ink mb-1">Subject Name *</label>
                  <Input value={slSubject} onChange={(e) => setSlSubject(e.target.value)} placeholder="e.g. DBMS" required />
                </div>
                <div>
                  <label className="block font-semibold text-ink mb-1">Code</label>
                  <Input value={slCode} onChange={(e) => setSlCode(e.target.value)} placeholder="CS301" />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-ink mb-1">Faculty</label>
                  <Input value={slFaculty} onChange={(e) => setSlFaculty(e.target.value)} placeholder="Optional" />
                </div>
                <div>
                  <label className="block font-semibold text-ink mb-1">Room / Lab</label>
                  <Input value={slRoom} onChange={(e) => setSlRoom(e.target.value)} placeholder="e.g. A-204" />
                </div>
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <Button type="button" variant="outline" onClick={() => setSlotModalOpen(false)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={slSaving}>
                  {slSaving ? 'Saving...' : editingSlot ? 'Save Changes' : 'Add Period'}
                </Button>
              </div>
            </form>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      {/* Upload File / Image Dialog (PDF, CSV, DOCX, TXT, PNG, JPG, WEBP, GIF) */}
      <Dialog.Root open={uploadModalOpen} onOpenChange={setUploadModalOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/55 backdrop-blur-sm" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[92vw] max-w-md -translate-x-1/2 -translate-y-1/2 rounded-3xl border border-border bg-surface p-6 shadow-2xl space-y-4 focus:outline-none">
            <div className="flex items-center justify-between">
              <Dialog.Title className="font-heading font-bold text-base text-ink">
                {uploadTarget === 'calendar'
                  ? 'Upload Academic Calendar'
                  : 'Upload Section Timetable'}
              </Dialog.Title>
              <Dialog.Close asChild>
                <Button type="button" variant="ghost" size="icon" aria-label="Close">
                  <X size={16} />
                </Button>
              </Dialog.Close>
            </div>
            <Dialog.Description className="text-xs text-ink-muted">
              Supports PDF, CSV, DOCX, TXT, MD, PNG, JPG, WEBP, and GIF.
            </Dialog.Description>
            {uploadError && (
              <div className="rounded-xl border border-weak/30 bg-weak/10 px-3 py-2 text-xs text-weak">
                {uploadError}
              </div>
            )}
            {uploadFeedback && (
              <div className="rounded-xl border border-good/30 bg-good/10 px-3 py-2 text-xs text-good">
                {uploadFeedback}
              </div>
            )}
            <form onSubmit={handleImportFile} className="space-y-3 text-xs">
              <div className={uploadTarget === 'timetable' ? 'grid grid-cols-2 gap-3' : ''}>
                <div>
                  <label className="block font-semibold text-ink mb-1">Semester *</label>
                  <Input
                    value={uploadSemester}
                    onChange={(e) => setUploadSemester(e.target.value)}
                    placeholder="e.g. III-I Sem"
                    required
                  />
                </div>
                {uploadTarget === 'timetable' && (
                  <div>
                    <label className="block font-semibold text-ink mb-1">Section *</label>
                    <Input
                      value={uploadSection}
                      onChange={(e) => setUploadSection(e.target.value)}
                      placeholder="e.g. CSE-A"
                      required
                    />
                  </div>
                )}
              </div>

              <div>
                <label className="block font-semibold text-ink mb-1">Select File or Image *</label>
                <input
                  type="file"
                  accept=".pdf,.csv,.txt,.md,.docx,.png,.jpg,.jpeg,.webp,.gif"
                  onChange={(e) => setUploadFile(e.target.files?.[0] || null)}
                  className="w-full rounded-xl border border-border bg-canvas/70 p-2.5 text-xs text-ink file:mr-3 file:rounded-lg file:border-0 file:bg-focus file:px-3 file:py-1 file:text-[11px] file:font-semibold file:text-white hover:file:bg-focus-hover"
                  required
                />
                {uploadFile && (
                  <p className="mt-1 text-[10px] font-mono text-ink-muted truncate">
                    Selected: {uploadFile.name} ({(uploadFile.size / 1024).toFixed(1)} KB)
                  </p>
                )}
              </div>

              <div className="flex items-center justify-between">
                <label className="inline-flex items-center gap-1.5 text-[11px] text-ink-muted cursor-pointer">
                  <input
                    type="checkbox"
                    checked={uploadReplace}
                    onChange={(e) => setUploadReplace(e.target.checked)}
                    className="rounded border-border"
                  />
                  <span>
                    {uploadTarget === 'calendar'
                      ? 'Replace existing semester events'
                      : 'Replace existing section'}
                  </span>
                </label>
                {uploadTarget === 'timetable' && (
                  <Button type="button" variant="link" size="sm" onClick={handleDownloadSampleCsv}>
                    Sample CSV
                  </Button>
                )}
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <Button type="button" variant="outline" onClick={() => setUploadModalOpen(false)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={uploading}>
                  {uploading ? 'Extracting...' : 'Upload & Import'}
                </Button>
              </div>
            </form>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  );
};
