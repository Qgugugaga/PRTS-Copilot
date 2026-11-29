use std::{
    ffi::c_void,
    io,
    os::windows::{io::AsRawHandle, process::CommandExt},
    ptr,
    process::{Child, Command},
};

type RawHandle = *mut c_void;
const INVALID_HANDLE: RawHandle = -1_isize as RawHandle;

#[repr(C)]
struct ThreadEntry {
    size: u32,
    usage: u32,
    id: u32,
    owner: u32,
    base_priority: i32,
    delta_priority: i32,
    flags: u32,
}

#[repr(C)]
#[derive(Default)]
struct JobLimits {
    process_time: i64,
    job_time: i64,
    flags: u32,
    min_working_set: usize,
    max_working_set: usize,
    active_limit: u32,
    affinity: usize,
    priority: u32,
    scheduling: u32,
    io_counters: [u64; 6],
    process_memory: usize,
    job_memory: usize,
    peak_process_memory: usize,
    peak_job_memory: usize,
}

#[link(name = "kernel32")]
unsafe extern "system" {
    fn CreateMutexW(attributes: RawHandle, initial_owner: i32, name: *const u16) -> RawHandle;
    fn CreateJobObjectW(attributes: RawHandle, name: *const u16) -> RawHandle;
    fn SetInformationJobObject(job: RawHandle, class: i32, data: *const c_void, size: u32) -> i32;
    fn AssignProcessToJobObject(job: RawHandle, process: RawHandle) -> i32;
    fn CreateToolhelp32Snapshot(flags: u32, pid: u32) -> RawHandle;
    fn Thread32First(snapshot: RawHandle, entry: *mut ThreadEntry) -> i32;
    fn Thread32Next(snapshot: RawHandle, entry: *mut ThreadEntry) -> i32;
    fn OpenThread(access: u32, inherit: i32, id: u32) -> RawHandle;
    fn ResumeThread(thread: RawHandle) -> u32;
    fn CloseHandle(handle: RawHandle) -> i32;
    fn GetLastError() -> u32;
}

#[link(name = "bcrypt")]
unsafe extern "system" {
    fn BCryptGenRandom(algorithm: RawHandle, buffer: *mut u8, size: u32, flags: u32) -> i32;
}

pub struct Handle(RawHandle);

impl Handle {
    fn new(raw: RawHandle) -> io::Result<Self> {
        if raw.is_null() || raw == INVALID_HANDLE {
            Err(io::Error::last_os_error())
        } else {
            Ok(Self(raw))
        }
    }
}

impl Drop for Handle {
    fn drop(&mut self) {
        unsafe { CloseHandle(self.0) };
    }
}

pub fn single_instance() -> io::Result<Option<Handle>> {
    let name: Vec<u16> = "Local\\PRTS.Copilot.I1.Workbench".encode_utf16().chain([0]).collect();
    let raw = unsafe { CreateMutexW(ptr::null_mut(), 0, name.as_ptr()) };
    let status = unsafe { GetLastError() };
    let handle = Handle::new(raw)?;
    Ok((status != 183).then_some(handle))
}

pub fn session_token() -> io::Result<String> {
    let mut bytes = [0u8; 32];
    if unsafe { BCryptGenRandom(ptr::null_mut(), bytes.as_mut_ptr(), 32, 2) } != 0 {
        return Err(io::Error::other("CSPRNG failed"));
    }
    Ok(bytes.iter().map(|byte| format!("{byte:02x}")).collect())
}

pub fn spawn_owned(command: &mut Command) -> io::Result<(Child, Handle)> {
    let job = Handle::new(unsafe { CreateJobObjectW(ptr::null_mut(), ptr::null()) })?;
    let limits = JobLimits { flags: 0x2000, ..Default::default() }; // KILL_ON_JOB_CLOSE
    if unsafe { SetInformationJobObject(job.0, 9, ptr::from_ref(&limits).cast(), size_of::<JobLimits>() as u32) } == 0 {
        return Err(io::Error::last_os_error());
    }
    let mut child = command.creation_flags(0x0000_0004 | 0x0800_0000).spawn()?;
    let assigned = unsafe { AssignProcessToJobObject(job.0, child.as_raw_handle().cast()) };
    let result = if assigned == 0 { Err(io::Error::last_os_error()) } else { resume_primary(child.id()) };
    if let Err(error) = result {
        let _ = child.kill();
        let _ = child.wait();
        return Err(error);
    }
    Ok((child, job))
}

fn resume_primary(pid: u32) -> io::Result<()> {
    let snapshot = Handle::new(unsafe { CreateToolhelp32Snapshot(0x0000_0004, 0) })?;
    let mut entry: ThreadEntry = unsafe { std::mem::zeroed() };
    entry.size = size_of::<ThreadEntry>() as u32;
    let mut more = unsafe { Thread32First(snapshot.0, &mut entry) };
    let mut thread_id = None;
    while more != 0 {
        if entry.owner == pid && thread_id.replace(entry.id).is_some() {
            return Err(io::Error::other("new suspended child has more than one thread"));
        }
        entry.size = size_of::<ThreadEntry>() as u32;
        more = unsafe { Thread32Next(snapshot.0, &mut entry) };
    }
    let id = thread_id.ok_or_else(|| io::Error::other("suspended child thread not found"))?;
    let thread = Handle::new(unsafe { OpenThread(0x0002, 0, id) })?;
    if unsafe { ResumeThread(thread.0) } != 1 {
        return Err(io::Error::other("suspended child did not resume"));
    }
    Ok(())
}
