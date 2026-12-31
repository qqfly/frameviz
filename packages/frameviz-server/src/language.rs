// Read the viewer machine's ordered preferences, never those of a remote producer.
pub fn chinese() -> bool {
    #[cfg(target_os = "macos")]
    {
        let result = std::process::Command::new("/usr/bin/defaults")
            .args(["read", "-g", "AppleLanguages"]).output();
        if let Ok(out) = result {
            for item in String::from_utf8_lossy(&out.stdout).lines() {
                let lang = item.trim().trim_start_matches('"').split(['-', '_', '"', ',']).next();
                match lang { Some("zh") => return true, Some("en") => return false, _ => {} }
            }
        }
    }
    #[cfg(windows)]
    {
        #[link(name="kernel32")]
        extern "system" {
            fn GetUserPreferredUILanguages(flags:u32, count:*mut u32, buf:*mut u16, size:*mut u32)->i32;
        }
        let (mut size,mut count)=(0,0);
        // MUI_LANGUAGE_NAME, a double-NUL terminated list, length in UTF-16 units.
        unsafe {
            GetUserPreferredUILanguages(8,&mut count,std::ptr::null_mut(),&mut size);
            let mut buf=vec![0;size as usize];
            if size>0 && GetUserPreferredUILanguages(8,&mut count,buf.as_mut_ptr(),&mut size)!=0 {
                for lang in buf.split(|c|*c==0){
                    match String::from_utf16_lossy(lang).split('-').next(){
                        Some("zh")=>return true,Some("en")=>return false,_=>{}
                    }
                }
            }
        }
    }
    false
}
