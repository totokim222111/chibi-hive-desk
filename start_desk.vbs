Option Explicit
Dim shell, files, root, python, app, pyBase, folder, candidate, pySideDir, envPath, dirPath
Set shell = CreateObject("WScript.Shell")
Set files = CreateObject("Scripting.FileSystemObject")
root = files.GetParentFolderName(WScript.ScriptFullName)
app = root & "\ui\app.py"
python = ""

' 1. Prefer a pythonw.exe on PATH that actually has PySide6 installed
For Each dirPath In Split(shell.ExpandEnvironmentStrings("%PATH%"), ";")
    dirPath = Trim(dirPath)
    If dirPath <> "" Then
        If Right(dirPath, 1) = "\" Then dirPath = Left(dirPath, Len(dirPath) - 1)
        candidate = dirPath & "\pythonw.exe"
        pySideDir = dirPath & "\Lib\site-packages\PySide6"
        If files.FileExists(candidate) And files.FolderExists(pySideDir) Then
            python = candidate
            Exit For
        End If
    End If
Next

' 2. Fallback: scan %LOCALAPPDATA%\Programs\Python\* for a Python with PySide6
If python = "" Then
    pyBase = shell.ExpandEnvironmentStrings("%LOCALAPPDATA%") & "\Programs\Python"
    If files.FolderExists(pyBase) Then
        For Each folder In files.GetFolder(pyBase).SubFolders
            candidate = folder.Path & "\pythonw.exe"
            pySideDir = folder.Path & "\Lib\site-packages\PySide6"
            If files.FileExists(candidate) And files.FolderExists(pySideDir) Then
                python = candidate
                Exit For
            End If
        Next
    End If
End If

' 3. Final fallback: default pythonw.exe on PATH
If python = "" Then
    python = "pythonw.exe"
End If

shell.CurrentDirectory = root
shell.Run """" & python & """ -B """ & app & """", 0, False
