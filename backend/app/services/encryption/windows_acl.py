"""Direct Windows owner and DACL checks for existing private directories."""
from ctypes import (POINTER, WinDLL, byref, c_ubyte, c_uint16, c_uint32, c_void_p,
                    c_wchar_p, create_string_buffer, sizeof, string_at)
from struct import unpack


def owner_only(path, *, initialize=False):
    # Same access descriptor created by private_directories: protected DACL,
    # exactly one explicit inheritable FullControl allow ACE for the owner.
    adv = WinDLL("advapi32", use_last_error=True)
    kernel = WinDLL("kernel32", use_last_error=True)
    ptr = c_void_p
    out = POINTER(ptr)
    word, dword = c_uint16, c_uint32
    kernel.GetCurrentProcess.restype = ptr
    kernel.CloseHandle.argtypes = [ptr]
    kernel.LocalFree.argtypes = [ptr]
    kernel.LocalFree.restype = ptr
    adv.OpenProcessToken.argtypes = [ptr, dword, out]
    adv.GetTokenInformation.argtypes = [ptr, dword, ptr, dword, POINTER(dword)]
    adv.GetNamedSecurityInfoW.argtypes = [c_wchar_p, dword, dword, out, out, out, out, out]
    adv.GetNamedSecurityInfoW.restype = dword
    adv.GetSecurityDescriptorControl.argtypes = [ptr, POINTER(word), POINTER(dword)]
    adv.GetAce.argtypes = [ptr, dword, out]
    adv.IsValidAcl.argtypes = [ptr]
    adv.IsValidSid.argtypes = [ptr]
    adv.EqualSid.argtypes = [ptr, ptr]
    adv.GetLengthSid.argtypes = [ptr]
    adv.GetLengthSid.restype = dword
    token, owner, acl, descriptor = ptr(), ptr(), ptr(), ptr()
    if not adv.OpenProcessToken(kernel.GetCurrentProcess(), 0x0008, byref(token)):
        return False
    try:
        # TokenUser starts with SID_AND_ATTRIBUTES.Sid.
        required = dword()
        adv.GetTokenInformation(token, 1, None, 0, byref(required))
        if not sizeof(ptr) <= required.value <= 65536:
            return False
        user = create_string_buffer(required.value)
        if not adv.GetTokenInformation(token, 1, user, sizeof(user), byref(required)):
            return False
        sid = ptr.from_buffer(user)
        if not sid or not adv.IsValidSid(sid):
            return False
        # SE_FILE_OBJECT, OWNER_SECURITY_INFORMATION | DACL_SECURITY_INFORMATION
        if adv.GetNamedSecurityInfoW(str(path), 1, 5, byref(owner), None, byref(acl), None, byref(descriptor)):
            return False
        if not owner or not acl or not descriptor or not adv.IsValidSid(owner) or not adv.EqualSid(owner, sid):
            return False
        if initialize:
            # Build exactly one inheritable, full-control allow entry for this user.
            # Never reset the ACL of a directory owned by another identity.
            adv.InitializeAcl.argtypes = [ptr, dword, dword]
            adv.AddAccessAllowedAceEx.argtypes = [ptr, dword, dword, dword, ptr]
            adv.SetNamedSecurityInfoW.argtypes = [c_wchar_p, dword, dword, ptr, ptr, ptr, ptr]
            adv.SetNamedSecurityInfoW.restype = dword
            restricted = create_string_buffer(16 + adv.GetLengthSid(sid))
            if not adv.InitializeAcl(restricted, sizeof(restricted), 2):
                return False
            if not adv.AddAccessAllowedAceEx(restricted, 2, 3, 0x1F01FF, sid):
                return False
            # DACL_SECURITY_INFORMATION | PROTECTED_DACL_SECURITY_INFORMATION.
            if adv.SetNamedSecurityInfoW(str(path), 1, 0x80000004, None, None, restricted, None):
                return False
            return owner_only(path)
        control, revision = word(), dword()
        if not adv.GetSecurityDescriptorControl(descriptor, byref(control), byref(revision)):
            return False
        if control.value & 0x1004 != 0x1004 or not adv.IsValidAcl(acl):
            return False
        if word.from_address(acl.value + 4).value != 1:
            return False
        ace = ptr()
        if not adv.GetAce(acl, 0, byref(ace)) or not ace:
            return False
        kind, flags, size, mask = unpack("<BBHI", string_at(ace, 8))
        if (kind, flags, mask) != (0, 3, 0x1F01FF) or size != 8 + adv.GetLengthSid(sid):
            return False
        trustee = ptr(ace.value + 8)
        if c_ubyte.from_address(trustee.value + 1).value * 4 + 16 != size:
            return False
        return bool(adv.IsValidSid(trustee) and adv.EqualSid(trustee, sid))
    finally:
        if descriptor:
            kernel.LocalFree(descriptor)
        kernel.CloseHandle(token)
