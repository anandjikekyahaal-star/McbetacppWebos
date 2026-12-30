if(NOT CPACK_TEMPORARY_DIRECTORY)
	message(FATAL_ERROR "CPACK_TEMPORARY_DIRECTORY is not set")
endif()

set(_stage "${CPACK_TEMPORARY_DIRECTORY}")
foreach(_excluded webos-tests .git cmake src)
	if(EXISTS "${_stage}/${_excluded}")
		message(FATAL_ERROR "Unexpected ${_excluded} in webOS package staging tree")
	endif()
endforeach()

if(EXISTS "${_stage}/b35tefi4zerh1.png")
	message(FATAL_ERROR "Unexpected root asset in webOS package staging tree: b35tefi4zerh1.png")
endif()
file(GLOB _excluded_cat_gifs "${_stage}/this-cat-*.gif")
file(GLOB _excluded_cat_pngs "${_stage}/this-cat-*.png")
if(_excluded_cat_gifs OR _excluded_cat_pngs)
	message(FATAL_ERROR "Unexpected root this-cat image in webOS package staging tree")
endif()

if(NOT CPACK_WEBOS_PYTHON OR NOT CPACK_WEBOS_FFMPEG OR NOT CPACK_WEBOS_RESOURCE_OPTIMIZER)
	message(FATAL_ERROR "webOS resource optimizer tools are not configured")
endif()
execute_process(
	COMMAND "${CPACK_WEBOS_PYTHON}" "${CPACK_WEBOS_RESOURCE_OPTIMIZER}"
		"optimize-resources" "${_stage}/resource" "${CPACK_WEBOS_FFMPEG}"
	COMMAND_ERROR_IS_FATAL ANY
)
