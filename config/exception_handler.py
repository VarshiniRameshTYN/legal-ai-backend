from rest_framework.views import exception_handler
from rest_framework.response import Response
from rest_framework import status

def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)

    if response is not None:
        if isinstance(response.data, list):
            response.data = {'detail': response.data}
        return Response({
            "status": "error",
            "message": response.data.get('detail', 'An error occurred.'),
            "errors": response.data,
            "code": response.status_code
        }, status=response.status_code)
    else:
        return Response({
            "status": "error",
            "message": str(exc),
            "errors": {},
            "code": status.HTTP_500_INTERNAL_SERVER_ERROR
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
