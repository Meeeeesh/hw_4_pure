"""
models.py — Data model for AttendanceChimp.

AttendanceChimp is an electronic class attendance tool.  Instructors create
courses and lectures; each lecture is assigned a random QR code.  Students
photograph the QR code and upload the image.  The system decodes the QR code,
matches it to a lecture, and records the attendance.

Entities
--------
- CourseProfile   : extends Django User → instructor-specific data
- StudentProfile  : extends Django User → student-specific data
- Course          : a course taught by one instructor
- Enrollment      : junction table linking students to courses
- Lecture         : a single class meeting (has a QR-code identifier)
- QRCodeUpload    : a student's uploaded QR-code photograph
"""

from django.db import models
from django.contrib.auth.models import User
import logging
import string
import random
from datetime import datetime
from django.utils import timezone
from PIL import Image

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# User profiles
# ---------------------------------------------------------------------------

class InstructorProfile(models.Model):
    """One-to-one extension of Django User for instructors."""
    user = models.OneToOneField(User, on_delete=models.CASCADE,
                                related_name='instructor_profile')

    def __str__(self):
        return f"Instructor: {self.user.username}"

class StudentProfile(models.Model):
    """One-to-one extension of Django User for students."""
    user = models.OneToOneField(User, on_delete=models.CASCADE,
                                related_name='student_profile')

    def __str__(self):
        return f"Student: {self.user.username}"


# ---------------------------------------------------------------------------
# Course / Enrollment
# ---------------------------------------------------------------------------

class Course(models.Model):
    """A course taught by a single instructor."""
    name = models.CharField(max_length=255, unique=True)
    instructor = models.ForeignKey(User, on_delete=models.CASCADE,
                                   related_name='courses_taught')
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    day_mon = models.BooleanField(default=False)
    day_tue = models.BooleanField(default=False)
    day_wed = models.BooleanField(default=False)
    day_thu = models.BooleanField(default=False)
    day_fri = models.BooleanField(default=False)

    def meets_on_day(self, weekday_int):
        """Return True if the course meets on the given weekday (0=Mon)."""
        return [self.day_mon, self.day_tue, self.day_wed,
                self.day_thu, self.day_fri][weekday_int]

    def __str__(self):
        return self.name


class Enrollment(models.Model):
    """Junction table: which students are enrolled in which courses."""
    student = models.ForeignKey(User, on_delete=models.CASCADE,
                                related_name='enrollments')
    course = models.ForeignKey(Course, on_delete=models.CASCADE,
                               related_name='enrollments')

    class Meta:
        unique_together = ('student', 'course')

    def __str__(self):
        return f"{self.student.username} → {self.course.name}"


# ---------------------------------------------------------------------------
# Lecture
# ---------------------------------------------------------------------------

def random_qr_data(length=16):
    return ''.join(random.choices(string.ascii_letters + string.digits, k=length))


class Lecture(models.Model):
    """A single class meeting for a course."""
    course = models.ForeignKey(Course, on_delete=models.CASCADE,
                               related_name='lectures')
    date = models.DateTimeField(auto_now_add=True)
    qr_data = models.CharField(max_length=256, unique=True,
                                    default= random_qr_data)

    def __str__(self):
        return f"{self.course.name} – {self.date}"


# ---------------------------------------------------------------------------
# QR Code Upload
# ---------------------------------------------------------------------------

class QRCodeUpload(models.Model):
    """A photograph of a QR code uploaded by a student."""
    student = models.ForeignKey(User, on_delete=models.CASCADE,
                                related_name='qr_uploads')
    lecture = models.ForeignKey(Lecture, on_delete=models.SET_NULL,
                                null=True, blank=True,
                                related_name='uploads')
    image = models.ImageField(upload_to='qr_uploads/', null=True, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    decoded_data = models.CharField(max_length=256, blank=True, default='')
    is_valid = models.BooleanField(default=False)

    def __str__(self):
        return f"Upload by {self.student.username} at {self.uploaded_at}"


# ---------------------------------------------------------------------------
# Helper  functions
# ---------------------------------------------------------------------------

def is_instructor(user):
    """Return True if the user has an InstructorProfile."""
    return hasattr(user, 'instructor_profile')


def is_student(user):
    """Return True if the user has a StudentProfile."""
    return hasattr(user, 'student_profile')


def _to_time(value):
    """Makes a datetime time from a string and returns it!"""
    if isinstance(value, str):
        return datetime.strptime(value, "%H:%M").time()
    return value

def getUploadsForCourse(course):
    """Returns qr code uploads for an inputted course.
    """
    course_obj = Course.objects.filter(name=course).first()
    if course_obj is None:
        return []

    start = _to_time(course_obj.start_time)
    end = _to_time(course_obj.end_time)
    if start is None or end is None:
        return []

    valid = []
    uploads = QRCodeUpload.objects.filter(lecture__course=course_obj)
    for upload in uploads:
        local = timezone.localtime(upload.uploaded_at)
        weekday = local.weekday()
        if weekday <= 4 and course_obj.meets_on_day(weekday) and start <= local.time() <= end:
            valid.append(upload)
    return valid

def decodeQR(image):
    """Return the text in an image's QR code.
    """
    try:
        from pyzbar.pyzbar import decode
        codes = decode(Image.open(image))
    except Exception:
        return None
    if codes:
        return codes[0].data.decode("utf-8")
    return None