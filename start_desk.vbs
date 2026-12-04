Option Explicit
Dim shell, files, root, python, app, pyBase, folder, candidate
Set shell = CreateObject("WScript.Shell")
Set files = CreateObject("Scripting.FileSystemObject")
root = files.GetParentFolderName(WScript.ScriptFullName)
app = root & "\ui\app.py"
python = ""
pyBase = shell.ExpandEnvironmentStrings("%LOCALAPPDATA%") & "\Programs\Python"
If files.FolderExists(pyBase) Then
    For Each folder In files.GetFolder(pyBase).SubFolders
        candidate = folder.Path & "\pythonw.exe"
        If files.FileExists(candidate) Then
            python = candidate
        End If
    Next
End If
If python = "" Then
    python = "pythonw.exe"
End If
shell.CurrentDirectory = root
shell.Run """" & python & """ -B """ & app & """", 0, False
