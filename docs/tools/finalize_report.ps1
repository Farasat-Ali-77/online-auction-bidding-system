# Opens the generated report in Microsoft Word, builds the table of contents,
# saves the .docx and exports a PDF copy next to it.
#   powershell -ExecutionPolicy Bypass -File docs\tools\finalize_report.ps1
param(
    [string]$Docx = (Join-Path $PSScriptRoot "..\Project_Report_Online_Auction_System.docx")
)
$Docx = (Resolve-Path $Docx).Path
$Pdf  = [IO.Path]::ChangeExtension($Docx, ".pdf")

$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
    $doc = $word.Documents.Open($Docx)
    foreach ($id in -20, -21) {                  # wdStyleTOC1, wdStyleTOC2: compact entries
        $pf = $doc.Styles.Item($id).ParagraphFormat
        $pf.SpaceBefore = 0; $pf.SpaceAfter = 2; $pf.LineSpacingRule = 0
    }
    foreach ($toc in $doc.TablesOfContents) { $toc.Update() }
    $doc.Fields.Update() | Out-Null
    foreach ($toc in $doc.TablesOfContents) { $toc.UpdatePageNumbers() }
    $doc.Save()
    $doc.ExportAsFixedFormat($Pdf, 17)          # 17 = wdExportFormatPDF
    "pages: " + $doc.ComputeStatistics(2)        # 2 = wdStatisticPages
    $doc.Close([ref]0)
    "saved $Docx"
    "saved $Pdf"
}
finally {
    $word.Quit()
    [Runtime.InteropServices.Marshal]::ReleaseComObject($word) | Out-Null
}
