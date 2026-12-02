package com.margelo.nitro.app.textmeasure

import android.content.res.Resources
import android.graphics.Typeface
import android.text.Layout
import android.text.StaticLayout
import android.text.TextPaint
import kotlin.math.ceil

// Android port of ios/HybridTextMeasure.swift (added for the Android run; not part of the original benchmark).
// Measures text the way NitroUI's <Text> does on Android: a TextView with the default typeface, the font
// size in sp, and font padding included. StaticLayout gives the same height as that TextView's measure pass.
class HybridTextMeasure : HybridTextMeasureSpec() {
  private val metrics
    get() = Resources.getSystem().displayMetrics

  override val screenWidth: Double
    get() = (metrics.widthPixels / metrics.density).toDouble()

  override fun heights(texts: Array<String>, fontSize: Double, width: Double): DoubleArray {
    val density = metrics.density
    val paint = TextPaint(TextPaint.ANTI_ALIAS_FLAG)
    paint.typeface = Typeface.DEFAULT
    @Suppress("DEPRECATION")
    paint.textSize = fontSize.toFloat() * metrics.scaledDensity
    val widthPixels = ceil(width * density).toInt().coerceAtLeast(1)
    return DoubleArray(texts.size) { index ->
      val text = texts[index]
      val layout =
        StaticLayout.Builder.obtain(text, 0, text.length, paint, widthPixels)
          .setAlignment(Layout.Alignment.ALIGN_NORMAL)
          .setIncludePad(true)
          .build()
      (layout.height / density).toDouble()
    }
  }

  // Launch arguments and the Documents export are only used to bake heights on an iPhone.
  override fun hasLaunchArgument(name: String): Boolean = false

  override fun writeDocument(name: String, contents: String) {}

  companion object : HybridTextMeasureSpec.Companion {
    override fun constructor() = HybridTextMeasure()
  }
}
