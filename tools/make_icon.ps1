# Rebuild the app's embedded, multi-resolution icon from the supplied vector artwork.
# Run on Windows with PowerShell. No runtime image library is required by MediaClean.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$source = Join-Path (Split-Path -Parent $PSScriptRoot) 'src'
[xml]$art = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $source 'icon.svg')
$culture = [Globalization.CultureInfo]::InvariantCulture

function Get-IconColor([string]$hex) {
    return [Drawing.ColorTranslator]::FromHtml($hex)
}

function New-IconBitmap([int]$side) {
    $bmp = [Drawing.Bitmap]::new($side, $side)
    $canvas = [Drawing.Graphics]::FromImage($bmp)
    $canvas.SmoothingMode = [Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $canvas.PixelOffsetMode = [Drawing.Drawing2D.PixelOffsetMode]::HighQuality
    $canvas.ScaleTransform($side/256.0, $side/256.0)
    foreach ($shape in $art.svg.ChildNodes) {
        $path = [Drawing.Drawing2D.GraphicsPath]::new()
        if ($shape.LocalName -eq 'rect') {
            $r = 2 * [int]$shape.rx
            $x = [int]$shape.x
            $y = [int]$shape.y
            $right = $x + [int]$shape.width - $r
            $bottom = $y + [int]$shape.height - $r
            $path.AddArc($x,$y,$r,$r,180,90)
            $path.AddArc($right,$y,$r,$r,270,90)
            $path.AddArc($right,$bottom,$r,$r,0,90)
            $path.AddArc($x,$bottom,$r,$r,90,90)
            $path.CloseFigure()
        } elseif ($shape.LocalName -eq 'polygon') {
            [Drawing.PointF[]]$vertices = foreach ($pair in ($shape.points -split ' ')) {
                $x,$y = $pair -split ','
                [Drawing.PointF]::new($x,$y)
            }
            $path.AddPolygon($vertices)
        } else {
            $path.Dispose()
            continue
        }
        if ($shape.fill -match '^url\(#(.+)\)$') {
            $key = $Matches[1]
            $axis = $art.svg.defs.linearGradient | Where-Object { $_.id -eq $key }
            $bounds = $path.GetBounds()
            $start = [Drawing.PointF]::new($bounds.X, $bounds.Y + [int]$axis.y1 * $bounds.Height)
            $end = [Drawing.PointF]::new(
                $bounds.X + [double]::Parse($axis.x2,$culture) * $bounds.Width,
                $bounds.Y + [double]::Parse($axis.y2,$culture) * $bounds.Height)
            $brush = [Drawing.Drawing2D.LinearGradientBrush]::new($start,$end,
                (Get-IconColor $axis.stop[0].'stop-color'),(Get-IconColor $axis.stop[1].'stop-color'))
            $brush.WrapMode = [Drawing.Drawing2D.WrapMode]::TileFlipXY
        } else {
            $brush = [Drawing.SolidBrush]::new((Get-IconColor $shape.fill))
        }
        $canvas.FillPath($brush, $path)
        $brush.Dispose()
        $path.Dispose()
    }
    $canvas.Dispose()
    $stream = [IO.MemoryStream]::new()
    $bmp.Save($stream, [Drawing.Imaging.ImageFormat]::Png)
    $bmp.Dispose()
    $bytes = $stream.ToArray()
    $stream.Dispose()
    return ,$bytes
}

$sizes = @(16,20,24,32,40,48,64,96,128,256)
$frames = @{}
foreach ($size in $sizes) { $frames[$size] = New-IconBitmap $size }
$ico = [IO.MemoryStream]::new()
$writer = [IO.BinaryWriter]::new($ico)
$writer.Write([uint16]0)
$writer.Write([uint16]1)
$writer.Write([uint16]$sizes.Count)
$offset = 6 + 16 * $sizes.Count
foreach ($size in $sizes) {
    $writer.Write([byte]($size % 256))
    $writer.Write([byte]($size % 256))
    $writer.Write([uint16]0)
    $writer.Write([uint16]1)
    $writer.Write([uint16]32)
    $writer.Write([uint32]$frames[$size].Length)
    $writer.Write([uint32]$offset)
    $offset += $frames[$size].Length
}
foreach ($size in $sizes) { $writer.Write([byte[]]$frames[$size]) }
$writer.Flush()
[IO.File]::WriteAllBytes((Join-Path $source 'icon.ico'), $ico.ToArray())
$writer.Dispose()
$ico.Dispose()
